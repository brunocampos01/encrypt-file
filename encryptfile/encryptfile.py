"""Encrypt and decrypt files with a password.

File format (version 2), all integers big-endian::

    magic "ENCF" (4) | version (1) | PBKDF2 iterations (4) | salt (16) | nonce (12)
    | AES-256-GCM ciphertext (n) | GCM tag (16)

The key is derived with PBKDF2-HMAC-SHA256. The header is authenticated as
associated data, so any change to it makes decryption fail.

Files written by encrypt-file 2.x (hex text ``salt-nonce-ciphertext``, 10,000
iterations) can still be decrypted.
"""

from __future__ import annotations

import hashlib
import locale
import os
import struct
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"ENCF"
VERSION = 2
ITERATIONS = 600_000
MAX_ITERATIONS = 10_000_000
SALT_SIZE = 16
NONCE_SIZE = 12
TAG_SIZE = 16
KEY_SIZE = 32
CHUNK_SIZE = 64 * 1024
ENC_SUFFIX = ".enc"
DEC_SUFFIX = ".dec"

_HEADER = struct.Struct(f">4sBI{SALT_SIZE}s{NONCE_SIZE}s")

LEGACY_ITERATIONS = 10_000
LEGACY_SALT_SIZE = 8


class EncryptFileError(Exception):
    """Base class for errors shown to the user."""


class NotEncryptedError(EncryptFileError):
    """The input is not a file produced by encrypt-file."""


class WrongPasswordError(EncryptFileError):
    """The password is wrong or the encrypted data was modified."""


class OutputExistsError(EncryptFileError):
    """The output file exists and overwriting was not allowed."""


def derive_key(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=KEY_SIZE)


def _read_chunks(src: BinaryIO, limit: int | None = None):
    remaining = limit
    while remaining is None or remaining > 0:
        size = CHUNK_SIZE if remaining is None else min(CHUNK_SIZE, remaining)
        chunk = src.read(size)
        if not chunk:
            return
        if remaining is not None:
            remaining -= len(chunk)
        yield chunk


def encrypt_stream(
    src: BinaryIO, dst: BinaryIO, password: str, iterations: int | None = None
) -> None:
    iterations = ITERATIONS if iterations is None else iterations
    salt = os.urandom(SALT_SIZE)
    nonce = os.urandom(NONCE_SIZE)
    header = _HEADER.pack(MAGIC, VERSION, iterations, salt, nonce)
    key = derive_key(password, salt, iterations)

    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    dst.write(header)
    for chunk in _read_chunks(src):
        dst.write(encryptor.update(chunk))
    dst.write(encryptor.finalize())
    dst.write(encryptor.tag)


def decrypt_stream(src: BinaryIO, dst: BinaryIO, password: str) -> None:
    """Decrypt ``src`` (must be seekable) into ``dst``.

    Plaintext is written before the GCM tag is checked, so callers must throw
    ``dst`` away when this raises. ``decrypt_file`` does that for you.
    """
    total = src.seek(0, os.SEEK_END)
    if total == 0:
        raise NotEncryptedError("The file is empty.")
    src.seek(0)
    if src.read(len(MAGIC)) == MAGIC:
        _decrypt_v2(src, dst, password, total)
    else:
        src.seek(0)
        _decrypt_legacy(src, dst, password)


def _decrypt_v2(src: BinaryIO, dst: BinaryIO, password: str, total: int) -> None:
    if total < _HEADER.size + TAG_SIZE:
        raise EncryptFileError("The encrypted file is truncated or corrupted.")
    src.seek(0)
    header = src.read(_HEADER.size)
    _, version, iterations, salt, nonce = _HEADER.unpack(header)
    if version != VERSION:
        raise EncryptFileError(f"Unsupported file format version {version}. Upgrade encrypt-file.")
    if not 1 <= iterations <= MAX_ITERATIONS:
        raise EncryptFileError("The encrypted file header is corrupted.")

    src.seek(total - TAG_SIZE)
    tag = src.read(TAG_SIZE)
    src.seek(_HEADER.size)

    key = derive_key(password, salt, iterations)
    decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
    decryptor.authenticate_additional_data(header)
    for chunk in _read_chunks(src, total - _HEADER.size - TAG_SIZE):
        dst.write(decryptor.update(chunk))
    try:
        dst.write(decryptor.finalize())
    except InvalidTag:
        raise WrongPasswordError("Wrong password, or the file is corrupted.") from None


def _decrypt_legacy(src: BinaryIO, dst: BinaryIO, password: str) -> None:
    """Decrypt the encrypt-file 2.x format: hex ``salt-nonce-ciphertext``."""
    not_encrypted = NotEncryptedError("The file is not encrypted.")
    try:
        parts = src.read().decode("ascii").strip().split("-")
        if len(parts) != 3:
            raise not_encrypted
        salt, nonce, ciphertext = (bytes.fromhex(p) for p in parts)
    except (UnicodeDecodeError, ValueError):
        raise not_encrypted from None
    if len(salt) != LEGACY_SALT_SIZE or len(nonce) != NONCE_SIZE or len(ciphertext) < TAG_SIZE:
        raise not_encrypted

    key = derive_key(password, salt, LEGACY_ITERATIONS)
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, None)
    except InvalidTag:
        raise WrongPasswordError("Wrong password, or the file is corrupted.") from None
    dst.write(_legacy_text_to_bytes(plaintext))


def _legacy_text_to_bytes(plaintext: bytes) -> bytes:
    """Rebuild the file bytes the way encrypt-file 2.x wrote them.

    2.x read and wrote files in text mode, so it stored UTF-8 text and wrote it
    back with the system encoding and line endings. Doing the same here gives
    back the original file on the machine that encrypted it.
    """
    text = plaintext.decode("utf-8")
    try:
        return text.replace("\n", os.linesep).encode(locale.getpreferredencoding(False))
    except UnicodeEncodeError:
        return plaintext


def default_output_path(input_path: Path, encrypting: bool) -> Path:
    if encrypting:
        return input_path.with_name(input_path.name + ENC_SUFFIX)
    if input_path.suffix == ENC_SUFFIX and input_path.stem:
        return input_path.with_suffix("")
    return input_path.with_name(input_path.name + DEC_SUFFIX)


def _write_atomically(
    input_path: Path,
    output_path: Path,
    overwrite: bool,
    write: Callable[[BinaryIO], None],
) -> None:
    """Write through a temp file in the same folder, then rename it into place.

    A failure leaves any existing output file untouched and no partial file.
    """
    if output_path.exists() and output_path.samefile(input_path):
        raise EncryptFileError("The output file must be different from the input file.")
    if output_path.exists() and not overwrite:
        raise OutputExistsError(f"{output_path} already exists. Use --force to overwrite it.")
    fd, tmp_name = tempfile.mkstemp(
        dir=output_path.parent, prefix=f".{output_path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "wb") as tmp:
            write(tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, output_path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def encrypt_file(
    input_path: str | os.PathLike,
    password: str,
    output_path: str | os.PathLike | None = None,
    overwrite: bool = False,
    iterations: int | None = None,
) -> Path:
    """Encrypt ``input_path``; by default the result goes to ``<input>.enc``."""
    input_path = Path(input_path)
    output = Path(output_path) if output_path else default_output_path(input_path, True)
    with input_path.open("rb") as src:
        _write_atomically(
            input_path,
            output,
            overwrite,
            lambda dst: encrypt_stream(src, dst, password, iterations),
        )
    return output


def decrypt_file(
    input_path: str | os.PathLike,
    password: str,
    output_path: str | os.PathLike | None = None,
    overwrite: bool = False,
) -> Path:
    """Decrypt ``input_path``; ``x.enc`` goes to ``x``, anything else to ``<input>.dec``."""
    input_path = Path(input_path)
    output = Path(output_path) if output_path else default_output_path(input_path, False)
    with input_path.open("rb") as src:
        _write_atomically(
            input_path, output, overwrite, lambda dst: decrypt_stream(src, dst, password)
        )
    return output

import locale
import os
import struct
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from encryptfile import encryptfile as ef
from encryptfile.encryptfile import (
    EncryptFileError,
    NotEncryptedError,
    OutputExistsError,
    WrongPasswordError,
    decrypt_file,
    encrypt_file,
)

PASSWORD = "correct horse battery staple"

CONTENTS = {
    "empty": b"",
    "text": "hello, olá, 你好\n".encode(),
    "crlf": b"line1\r\nline2\r\n",
    "lf": b"line1\nline2\n",
    "binary": bytes(range(256)) * 4,
    "multi_chunk": os.urandom(ef.CHUNK_SIZE * 3 + 7),
}


def write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def legacy_encrypt(password: str, plaintext: bytes) -> bytes:
    """The encrypt-file 2.x format, to check old files still decrypt."""
    salt, nonce = os.urandom(8), os.urandom(12)
    key = ef.derive_key(password, salt, ef.LEGACY_ITERATIONS)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, None)
    return f"{salt.hex()}-{nonce.hex()}-{ciphertext.hex()}".encode()


@pytest.mark.parametrize("name", CONTENTS)
def test_round_trip_is_byte_identical(tmp_path, name):
    original = write(tmp_path / f"{name}.bin", CONTENTS[name])

    encrypted = encrypt_file(original, PASSWORD)
    original.unlink()
    decrypted = decrypt_file(encrypted, PASSWORD)

    assert encrypted == tmp_path / f"{name}.bin.enc"
    assert decrypted == original
    assert decrypted.read_bytes() == CONTENTS[name]


def test_encrypted_file_hides_plaintext_and_has_header(tmp_path):
    plain = write(tmp_path / "a.txt", b"secret secret secret")
    data = encrypt_file(plain, PASSWORD).read_bytes()

    assert data.startswith(ef.MAGIC + bytes([ef.VERSION]))
    assert b"secret" not in data
    assert len(data) == ef._HEADER.size + len(b"secret secret secret") + ef.TAG_SIZE


def test_default_iterations_are_stored_in_header(tmp_path, monkeypatch):
    monkeypatch.setattr(ef, "ITERATIONS", 600_000)
    plain = write(tmp_path / "a.txt", b"x")
    header = encrypt_file(plain, PASSWORD).read_bytes()[: ef._HEADER.size]

    _, _, iterations, salt, _ = ef._HEADER.unpack(header)
    assert iterations == 600_000
    assert len(salt) == 16


def test_same_input_encrypts_differently_each_time(tmp_path):
    plain = write(tmp_path / "a.txt", b"same")
    first = encrypt_file(plain, PASSWORD, tmp_path / "1.enc").read_bytes()
    second = encrypt_file(plain, PASSWORD, tmp_path / "2.enc").read_bytes()
    assert first != second


def test_wrong_password_raises_and_writes_nothing(tmp_path):
    encrypted = encrypt_file(write(tmp_path / "a.txt", b"data"), PASSWORD)
    (tmp_path / "a.txt").unlink()

    with pytest.raises(WrongPasswordError):
        decrypt_file(encrypted, "wrong")

    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.txt.enc"]


@pytest.mark.parametrize("offset", [5, ef._HEADER.size + 1, -1])
def test_tampered_file_is_rejected(tmp_path, offset):
    encrypted = encrypt_file(write(tmp_path / "a.txt", b"some data"), PASSWORD)
    data = bytearray(encrypted.read_bytes())
    data[offset] ^= 0x01
    encrypted.write_bytes(bytes(data))

    with pytest.raises(EncryptFileError):
        decrypt_file(encrypted, PASSWORD, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_truncated_file_is_rejected(tmp_path):
    encrypted = tmp_path / "a.enc"
    encrypted.write_bytes(ef.MAGIC + b"\x02")
    with pytest.raises(EncryptFileError, match="truncated"):
        decrypt_file(encrypted, PASSWORD)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "empty"),
        (b"plain text", "not encrypted"),
        (b"abcd", "not encrypted"),
        (b"<xml>a-b-c</xml>", "not encrypted"),
        (b"\xff\xfe binary", "not encrypted"),
    ],
)
def test_decrypting_a_plain_file_says_why(tmp_path, data, message):
    plain = write(tmp_path / "a.txt", data)
    with pytest.raises(NotEncryptedError, match=message):
        decrypt_file(plain, PASSWORD)
    assert plain.read_bytes() == data
    assert not (tmp_path / "a.txt.dec").exists()


def test_legacy_v1_files_decrypt_like_version_2(tmp_path):
    """2.x wrote text with the system encoding and line endings; keep doing that."""
    encrypted = write(tmp_path / "old.txt.enc", legacy_encrypt(PASSWORD, "olá\n".encode()))
    expected = "olá\n".replace("\n", os.linesep).encode(locale.getpreferredencoding(False))
    assert decrypt_file(encrypted, PASSWORD).read_bytes() == expected


def test_legacy_v1_wrong_password(tmp_path):
    encrypted = write(tmp_path / "old.txt.enc", legacy_encrypt(PASSWORD, b"x"))
    with pytest.raises(WrongPasswordError):
        decrypt_file(encrypted, "wrong")


def test_unsupported_version_is_reported(tmp_path):
    header = struct.pack(">4sBI16s12s", ef.MAGIC, 99, 1000, b"s" * 16, b"n" * 12)
    encrypted = write(tmp_path / "a.enc", header + b"\x00" * 32)
    with pytest.raises(EncryptFileError, match="version 99"):
        decrypt_file(encrypted, PASSWORD)


def test_decrypt_without_enc_suffix_writes_dec_file(tmp_path):
    encrypted = encrypt_file(write(tmp_path / "a.txt", b"x"), PASSWORD, tmp_path / "blob")
    assert decrypt_file(encrypted, PASSWORD) == tmp_path / "blob.dec"


def test_existing_output_is_not_overwritten_without_flag(tmp_path):
    plain = write(tmp_path / "a.txt", b"new")
    existing = write(tmp_path / "a.txt.enc", b"keep me")

    with pytest.raises(OutputExistsError):
        encrypt_file(plain, PASSWORD)
    assert existing.read_bytes() == b"keep me"

    encrypt_file(plain, PASSWORD, overwrite=True)
    assert existing.read_bytes() != b"keep me"


def test_decrypt_refuses_to_overwrite_the_original(tmp_path):
    plain = write(tmp_path / "a.txt", b"original")
    encrypted = encrypt_file(plain, PASSWORD)
    with pytest.raises(OutputExistsError):
        decrypt_file(encrypted, PASSWORD)
    assert plain.read_bytes() == b"original"


def test_output_cannot_be_the_input(tmp_path):
    plain = write(tmp_path / "a.txt", b"data")
    with pytest.raises(EncryptFileError, match="different"):
        encrypt_file(plain, PASSWORD, plain, overwrite=True)
    assert plain.read_bytes() == b"data"


def test_missing_input_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        encrypt_file(tmp_path / "missing.txt", PASSWORD)

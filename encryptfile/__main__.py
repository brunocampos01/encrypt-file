"""Command-line interface: ``encrypt-file encrypt FILE`` / ``encrypt-file decrypt FILE``."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import time

from humanfriendly import format_timespan
from pyfiglet import Figlet

from encryptfile import __version__
from encryptfile.encryptfile import EncryptFileError, decrypt_file, encrypt_file

PASSWORD_ENV = "ENCRYPT_FILE_PASSWORD"


def _color(text: str, code: str, stream) -> str:
    if os.environ.get("NO_COLOR") or not stream.isatty():
        return text
    return f"\033[{code}m{text}\033[0m"


def _error(message: str) -> None:
    print(_color(f"Error: {message}", "91", sys.stderr), file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="encrypt-file",
        description="Encrypt or decrypt files with only one command.",
        epilog=(
            f"The password is asked for interactively. For scripts, set {PASSWORD_ENV} "
            "or use --password-file."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name, help_text, default_output in (
        ("encrypt", "encrypt a file", "FILE.enc"),
        ("decrypt", "decrypt a file", "FILE without .enc (or FILE.dec)"),
    ):
        command = commands.add_parser(name, help=help_text, description=help_text.capitalize())
        command.add_argument("file", metavar="FILE", help="file to read")
        command.add_argument(
            "-o", "--output", metavar="PATH", help=f"file to write (default: {default_output})"
        )
        command.add_argument(
            "-f", "--force", action="store_true", help="overwrite the output file if it exists"
        )
        command.add_argument(
            "--password-file", metavar="PATH", help="read the password from this file's first line"
        )
        command.add_argument(
            "--password",
            help="password on the command line (insecure: it ends up in shell history)",
        )
        command.add_argument("-q", "--quiet", action="store_true", help="print only errors")
    return parser


def _read_password(args: argparse.Namespace) -> str:
    if args.password is not None:
        print(
            "Warning: --password is visible in shell history and the process list. "
            f"Prefer the prompt, {PASSWORD_ENV} or --password-file.",
            file=sys.stderr,
        )
        password = args.password
    elif args.password_file:
        with open(args.password_file, encoding="utf-8") as reader:
            password = reader.readline().rstrip("\r\n")
    elif os.environ.get(PASSWORD_ENV):
        password = os.environ[PASSWORD_ENV]
    else:
        password = getpass.getpass("Password: ")
        if args.command == "encrypt" and password != getpass.getpass("Repeat password: "):
            raise EncryptFileError("The passwords do not match.")
    if not password:
        raise EncryptFileError("The password must not be empty.")
    return password


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    say = (lambda *_: None) if args.quiet else print

    say(Figlet(font="slant").renderText("encrypt file"))
    start = time.monotonic()
    try:
        password = _read_password(args)
        if args.command == "encrypt":
            say("Encrypting ...")
            output = encrypt_file(args.file, password, args.output, overwrite=args.force)
            say(_color(f"Encrypted file at {output}", "92", sys.stdout))
        else:
            say("Decrypting ...")
            output = decrypt_file(args.file, password, args.output, overwrite=args.force)
            say(_color(f"Decrypted file at {output}", "92", sys.stdout))
    except EncryptFileError as exc:
        _error(str(exc))
        return 1
    except OSError as exc:
        _error(f"{exc.strerror or exc}: {exc.filename or ''}".rstrip(": "))
        return 1
    except KeyboardInterrupt:
        _error("Cancelled.")
        return 130

    say(f"Execution time: {format_timespan(time.monotonic() - start)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

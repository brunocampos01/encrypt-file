# :page_with_curl:	_Encrypt File_ :lock:
[![CI](https://github.com/brunocampos01/encrypt-file/actions/workflows/ci.yml/badge.svg)](https://github.com/brunocampos01/encrypt-file/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
![License](https://img.shields.io/badge/Code%20License-MIT-blue.svg)

CLI to encrypt or decrypt files with only one command
```bash
$ encrypt-file encrypt plain_text.txt
                                    __     _____ __
  ___  ____  ____________  ______  / /_   / __(_) /__
 / _ \/ __ \/ ___/ ___/ / / / __ \/ __/  / /_/ / / _ \
/  __/ / / / /__/ /  / /_/ / /_/ / /_   / __/ / /  __/
\___/_/ /_/\___/_/   \__, / .___/\__/  /_/ /_/_/\___/
                    /____/_/

Password:
Repeat password:
Encrypting ...
Encrypted file at plain_text.txt.enc
Execution time: 0.62 seconds
```
The _encrypt file_ is a **CLI** for encrypting and decrypting files.

## Why should I use the _encrypt file_?
- **No Code**: When there is no need to code something you can simply use _encrypt file_.
- **Any file**: text, images, PDFs, archives; large files are processed in chunks.
- **Abstraction of cryptographic algorithms**: you don't need to know what goes on behind the scenes in _encrypt file_ (but if you want, just see it on github).

## Requirements
Python 3.10 or newer. Tested on Linux, Windows and macOS.

## Install
```sh
pip install encrypt-file
```

## Usage
- :lock: Encrypt :lock: (writes `plain_text.txt.enc`)
```bash
encrypt-file encrypt plain_text.txt
```

- :unlock: Decrypt :unlock: (writes `plain_text.txt`)
```bash
encrypt-file decrypt plain_text.txt.enc
```

The password is asked for without showing it. Options:

| Option | Meaning |
|---|---|
| `-o PATH`, `--output PATH` | file to write. Default: `FILE.enc` when encrypting; `FILE` without `.enc` (or `FILE.dec`) when decrypting |
| `-f`, `--force` | overwrite the output file if it exists (by default it is never overwritten) |
| `--password-file PATH` | read the password from the first line of a file |
| `ENCRYPT_FILE_PASSWORD` env var | password for scripts |
| `--password TEXT` | password on the command line; **insecure** (shell history, process list) |
| `-q`, `--quiet` | print only errors |

The original file is kept. Delete it yourself after checking that the encrypted file decrypts.

## What is the security level?
- **AES-256-GCM** authenticated encryption: a wrong password or any change to the encrypted file is detected and nothing is written.
- **PBKDF2-HMAC-SHA256** key derivation with a 16-byte random salt and 600,000 iterations ([OWASP recommendation](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#pbkdf2)), so weak passwords are harder to brute-force. A strong password still matters.
- Output files are written to a temporary file first and then renamed, so a failure never leaves a half-written file.

### File format (version 2)
```
"ENCF" (4 bytes) | version (1) | iterations (4) | salt (16) | nonce (12) | ciphertext | GCM tag (16)
```
The header is authenticated together with the ciphertext.

### Upgrading from 2.x
- The CLI now uses commands: `encrypt-file encrypt FILE` instead of `--func encrypt --file FILE`.
- Files encrypted with 2.x still decrypt. New files use the version 2 format, which 2.x cannot read.
- Decrypting `x.enc` now writes `x` instead of overwriting `x.enc`.

## Release
1. Update `__version__` in `encryptfile/__init__.py` and merge to `main`.
2. Tag and push:
   ```sh
   git tag v3.0.0
   git push origin v3.0.0
   ```
3. The [Release workflow](https://github.com/brunocampos01/encrypt-file/blob/main/.github/workflows/release.yml) tests the package, builds it and publishes it to PyPI.

Publishing uses PyPI trusted publishing, so no token is stored in the repo.
It needs a one-time setup on PyPI: *Manage project → Publishing → Add a trusted publisher* with
owner `brunocampos01`, repository `encrypt-file`, workflow `release.yml` and environment `pypi`.

---

<p  align="center">
	<br/>
	<a href="mailto:brunocampos01@gmail.com" target="_blank"><img src="https://github.com/brunocampos01/brunocampos01/blob/main/images/email.png" width="30">
	</a>
	<a href="https://stackoverflow.com/users/8329698/bruno-campos" target="_blank"><img src="https://github.com/brunocampos01/brunocampos01/blob/main/images/stackoverflow.png" width="30">
	</a>
	<a href="https://www.linkedin.com/in/brunocampos01" target="_blank"><img src="https://github.com/brunocampos01/brunocampos01/blob/main/images/linkedin.png" width="30">
	</a>
	<a href="https://github.com/brunocampos01" target="_blank"><img src="https://github.com/brunocampos01/brunocampos01/blob/main/images/github.png" width="30"></a>
	<a href="https://medium.com/@brunocampos01" target="_blank"><img src="https://github.com/brunocampos01/brunocampos01/blob/main/images/medium.png" width="30">
	</a>
</p>

import pytest

from encryptfile import __main__ as cli

PASSWORD = "s3cret-pass"


@pytest.fixture(autouse=True)
def no_password_env(monkeypatch):
    monkeypatch.delenv(cli.PASSWORD_ENV, raising=False)


def run(*args):
    return cli.main(list(args))


def test_encrypt_then_decrypt_with_env_password(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(cli.PASSWORD_ENV, PASSWORD)
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"hello\n")

    assert run("encrypt", str(plain)) == 0
    plain.unlink()
    assert run("decrypt", str(tmp_path / "a.txt.enc")) == 0

    assert plain.read_bytes() == b"hello\n"
    out = capsys.readouterr().out
    assert "Encrypted file at" in out
    assert "Decrypted file at" in out
    assert PASSWORD not in out


def test_password_prompt_asks_twice_when_encrypting(tmp_path, monkeypatch):
    answers = iter([PASSWORD, PASSWORD])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: next(answers))
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"x")

    assert run("encrypt", "-q", str(plain)) == 0
    assert next(answers, None) is None


def test_password_prompt_mismatch_fails(tmp_path, monkeypatch, capsys):
    answers = iter(["one", "two"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: next(answers))
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"x")

    assert run("encrypt", "-q", str(plain)) == 1
    assert "do not match" in capsys.readouterr().err
    assert not (tmp_path / "a.txt.enc").exists()


def test_password_file(tmp_path):
    secret = tmp_path / "pw"
    secret.write_text(PASSWORD + "\r\n")
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"x")

    assert run("encrypt", "-q", "--password-file", str(secret), str(plain)) == 0
    assert (
        run(
            "decrypt",
            "-q",
            "--password",
            PASSWORD,
            "-o",
            str(tmp_path / "b"),
            str(tmp_path / "a.txt.enc"),
        )
        == 0
    )
    assert (tmp_path / "b").read_bytes() == b"x"


def test_password_flag_warns(tmp_path, capsys):
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"x")
    assert run("encrypt", "-q", "--password", PASSWORD, str(plain)) == 0
    assert "Warning" in capsys.readouterr().err


def test_wrong_password_is_a_clean_error(tmp_path, monkeypatch, capsys):
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"x")
    monkeypatch.setenv(cli.PASSWORD_ENV, PASSWORD)
    run("encrypt", "-q", str(plain))
    monkeypatch.setenv(cli.PASSWORD_ENV, "wrong")

    assert run("decrypt", "-q", "-o", str(tmp_path / "out"), str(tmp_path / "a.txt.enc")) == 1
    err = capsys.readouterr().err
    assert "Wrong password" in err
    assert "Traceback" not in err


def test_missing_file_is_a_clean_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(cli.PASSWORD_ENV, PASSWORD)
    assert run("encrypt", "-q", str(tmp_path / "missing.txt")) == 1
    assert "missing.txt" in capsys.readouterr().err


def test_force_overwrites(tmp_path, monkeypatch):
    monkeypatch.setenv(cli.PASSWORD_ENV, PASSWORD)
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"x")
    assert run("encrypt", "-q", str(plain)) == 0
    assert run("encrypt", "-q", str(plain)) == 1
    assert run("encrypt", "-q", "--force", str(plain)) == 0


def test_invalid_command_exits_with_usage_error(capsys):
    with pytest.raises(SystemExit) as exc:
        run("foo", "a.txt")
    assert exc.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_empty_password_is_rejected(tmp_path, capsys):
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"x")
    assert run("encrypt", "-q", "--password", "", str(plain)) == 1
    assert "empty" in capsys.readouterr().err

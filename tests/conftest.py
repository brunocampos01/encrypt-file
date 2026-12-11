import pytest

from encryptfile import encryptfile


@pytest.fixture(autouse=True)
def fast_kdf(monkeypatch):
    """Keep tests fast: the real iteration count is checked in its own test."""
    monkeypatch.setattr(encryptfile, "ITERATIONS", 1_000)

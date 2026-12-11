# Notes About Create and Test This Project

## Development setup
```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Execute Tests and Lint
```bash
pytest
ruff check .
ruff format --check .
```
CI runs the same checks on Linux, Windows and macOS for Python 3.10 to 3.14.

## Publishing Module to PyPI
The version is `__version__` in `encryptfile/__init__.py`.

### Building Package
```bash
python -m build
twine check dist/*
```

### Upload
To upload the package to PyPI, I use [Twine](https://twine.readthedocs.io/en/stable/):
```bash
twine upload dist/*
```

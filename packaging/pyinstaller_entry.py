"""Entry point for the PyInstaller one-file build (see .github/workflows/release.yml).

PyInstaller runs its script as __main__, so it cannot use fw16led/__main__.py
directly (that module uses relative imports).
"""
from fw16led.__main__ import main

if __name__ == "__main__":
    main()

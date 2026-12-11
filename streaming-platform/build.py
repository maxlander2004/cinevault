"""Build the native desktop app into a single folder with PyInstaller.

Run from the streaming-platform directory:
    python build.py

The output is dist/KindVault/KindVault.exe on Windows, or
dist/KindVault/KindVault elsewhere. Zip the whole dist/KindVault folder and
ship it.
"""

import os
import sys

import PyInstaller.__main__

HERE = os.path.dirname(os.path.abspath(__file__))

PyInstaller.__main__.run([
    "desktop.py",
    "--name", "KindVault",
    "--noconfirm",
    "--clean",
    "--windowed",
    "--add-data", "static" + os.pathsep + "static",
    # QtMultimedia is imported lazily inside desktop.py, so PyInstaller does not
    # see it from the static import scan; list it explicitly so playback works.
    "--hidden-import", "PyQt6.QtMultimedia",
    "--hidden-import", "PyQt6.QtMultimediaWidgets",
])

print("Build finished. See dist/KindVault/")

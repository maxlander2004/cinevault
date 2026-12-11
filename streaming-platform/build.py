"""Build the native desktop app into a single folder with PyInstaller.

Run from the streaming-platform directory:
    python build.py

The output is dist/CineVault/CineVault.exe on Windows, or
dist/CineVault/CineVault elsewhere. Zip the whole dist/CineVault folder and
ship it.
"""

import os
import sys

import PyInstaller.__main__

HERE = os.path.dirname(os.path.abspath(__file__))

PyInstaller.__main__.run([
    "desktop.py",
    "--name", "CineVault",
    "--noconfirm",
    "--clean",
    "--windowed",
    "--add-data", "static" + os.pathsep + "static",
    "--icon", "icon.ico",
    # QtMultimedia is imported lazily inside desktop.py, so PyInstaller does not
    # see it from the static import scan; list it explicitly so playback works.
    "--hidden-import", "PyQt6.QtMultimedia",
    "--hidden-import", "PyQt6.QtMultimediaWidgets",
])

print("Build finished. See dist/CineVault/")

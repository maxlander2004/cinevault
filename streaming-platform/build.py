#!/usr/bin/env python3
"""Build the standalone desktop app with PyInstaller.

Usage:
    python3 build.py
Requires: pip install pyinstaller PyQt6

The output is dist/StreamingPlatformReader/StreamingPlatformReader.exe on
Windows, or dist/StreamingPlatformReader/StreamingPlatformReader elsewhere.
"""
import os
import subprocess
import sys

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--windowed",
    "--name", "StreamingPlatformReader",
    "--add-data", "static%sstatic" % os.pathsep,
    "--hidden-import", "PyQt6.QtMultimedia",
    "--hidden-import", "PyQt6.QtMultimediaWidgets",
    "desktop.py",
]
subprocess.run(cmd, check=True)
print("Build finished. See dist/StreamingPlatformReader/")

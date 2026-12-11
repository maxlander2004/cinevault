#!/usr/bin/env python3
"""Build a standalone desktop executable with PyInstaller.

Usage:
    python3 build.py
Requires: pip install pyinstaller
"""
import subprocess
import sys

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--windowed",
    "--name", "StreamingPlatformReader",
    "--add-data", "static:static",
    "app.py",
]
subprocess.run(cmd, check=True)
print("Build finished. See dist/StreamingPlatformReader")

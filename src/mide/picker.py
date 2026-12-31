"""Opens the computer's own window for choosing a folder. The web page can't: browsers hide real paths."""
from __future__ import annotations

import os
import shutil
import subprocess

from .system import system

SCRIPT = ("Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.FolderBrowserDialog; "
          "$w = New-Object System.Windows.Forms.Form -Property @{TopMost=$true}; if ($d.ShowDialog($w) -eq 'OK') { [Console]::OutputEncoding = [Text.Encoding]::UTF8; $d.SelectedPath }")


def command() -> list[str] | None:
    if system() == "mac":
        return ["osascript", "-e", 'tell application "System Events" to activate', "-e",
                'tell application "System Events" to POSIX path of (choose folder with prompt "Choose a folder for mide to read")']
    if system() == "windows":
        return ["powershell", "-NoProfile", "-STA", "-Command", SCRIPT]
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return None
    if shutil.which("zenity"):
        return ["zenity", "--file-selection", "--directory", "--title=Choose a folder for mide to read"]
    if shutil.which("kdialog"):
        return ["kdialog", "--getexistingdirectory", os.path.expanduser("~")]
    return None


def choose_folder() -> tuple[str | None, bool]:
    """(the folder, or None if the person closed the window; whether there was a window at all)"""
    c = command()
    if not c:
        return None, False
    try:
        r = subprocess.run(c, stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return None, False
    path = r.stdout.decode("utf-8", "replace").strip()
    if path:
        return path, True
    said = r.stderr.decode("utf-8", "replace").lower()
    closed = r.returncode in (0, 1) and not any(x in said for x in ("not allowed", "not authorized", "cannot open display", "error:")) or "cancel" in said
    return None, closed

"""Opens the web chat. A link is only shown if no browser turns up."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
import webbrowser

from .system import system


def _quiet(*command: str) -> bool:
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10).returncode == 0
    except subprocess.TimeoutExpired:
        return True  # still running, which is what a browser does
    except OSError:
        return False


def _wsl() -> bool:
    return system() == "linux" and ("WSL_DISTRO_NAME" in os.environ or os.path.exists("/proc/sys/fs/binfmt_misc/WSLInterop"))


def ways(url: str) -> list:
    """Each way to open a page on this computer, best first."""
    if system() == "mac":
        return [lambda: _quiet("open", url), lambda: webbrowser.open(url)]
    if system() == "windows":
        return [lambda: os.startfile(url) or True, lambda: webbrowser.open(url)]
    if _wsl():  # the browser is on the Windows side
        return [lambda: shutil.which("wslview") is not None and _quiet("wslview", url), lambda: _quiet("cmd.exe", "/c", "start", "", url), lambda: _quiet("explorer.exe", url) or True]
    if "BROWSER" in os.environ:
        return [lambda: webbrowser.open(url)]
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return []  # no screen. Python would start a text browser inside this terminal
    return [lambda: shutil.which("xdg-open") is not None and _quiet("xdg-open", url), lambda: webbrowser.open(url)]


def answers(port: int, seconds: float = 60) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.05)
    return False


def _say(text: str) -> None:
    print(text, flush=True)


def open_page(url: str, port: int, arrived, say=_say, patience: float = 8) -> bool:
    """Wait for the server, open the page, and make sure someone came. `arrived()` tells if the page was fetched."""
    if not answers(port):
        return False
    for way in ways(url):
        opened: list = []

        def run(way=way, opened=opened):
            try:
                opened.append(bool(way()))
            except (OSError, webbrowser.Error):
                opened.append(False)
        threading.Thread(target=run, daemon=True).start()  # some openers only return once the browser is closed
        for wait, slow in ((patience, True), (patience * 8, False)):  # a browser's first start can take a while
            end = time.monotonic() + wait
            while time.monotonic() < end and opened != [False]:
                if arrived():
                    say("\n  mide is open in your browser. Keep this window open. Press Ctrl+C to stop.")
                    return True
                time.sleep(0.05)
            if slow and opened != [False]:
                say(f"\n  Your browser is taking its time. If nothing opens, go to {url}")
        if opened != [False]:
            return False  # something was started. Starting another would open the page twice
    say(f"\n  Open this in your browser: {url}\n  Keep this window open. Press Ctrl+C to stop.")
    return False

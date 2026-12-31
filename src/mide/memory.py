"""How much memory this computer has, and how much could be used right now. In GB, or None if it won't say."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .system import system


def _windows() -> tuple[float, float] | None:
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), *((n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e"))]
    s = Status()
    s.length = ctypes.sizeof(s)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
        return None
    return s.total / 1e9, s.free / 1e9


def _mac_free(report: str) -> float | None:
    """From `vm_stat`: pages nobody uses, and pages that can be taken back at once."""
    size = re.search(r"page size of (\d+)", report)
    pages = [int(n) for n in re.findall(r"^Pages (?:free|inactive|speculative|purgeable):\s+(\d+)", report, re.M)]
    return int(size[1]) * sum(pages) / 1e9 if size and pages else None


def free_memory() -> float | None:
    try:
        if system() == "windows":
            both = _windows()
            return both[1] if both else None
        if system() == "mac":
            return _mac_free(subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout)
        m = re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(encoding="utf-8"))
        return int(m[1]) / 1e6 if m else None
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None


def total_memory() -> float | None:
    try:
        if system() == "windows":
            both = _windows()
            return both[0] if both else None
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
    except (OSError, ValueError, AttributeError):
        return None

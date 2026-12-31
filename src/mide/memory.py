"""How much memory could be used right now."""
from __future__ import annotations

import re
from pathlib import Path


def free_memory() -> float | None:
    """In GB, or None where the system doesn't say (Mac and Windows)."""
    try:
        m = re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(encoding="utf-8"))
        return int(m[1]) / 1e6 if m else None
    except OSError:
        return None

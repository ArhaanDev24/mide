"""What to tell a person when something went wrong."""
from __future__ import annotations

import errno

from .backends.base import TooLong
from .check import CheckError


def plainly(e: BaseException) -> str:
    if isinstance(e, (CheckError, TooLong)):
        return str(e)
    if isinstance(e, MemoryError) or "out of memory" in str(e).lower() or "can't allocate memory" in str(e).lower():
        return "Your computer ran out of memory. Try a smaller model."
    if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT if hasattr(errno, "EDQUOT") else errno.ENOSPC):
        return "The disk is full, so mide can't keep its log. Make some room and try again."
    if isinstance(e, FileNotFoundError) and e.filename:
        return f"There is no file at {e.filename}."
    if isinstance(e, ModuleNotFoundError):
        return "This needs the full install. Run the install line from the website again."
    return f"Something broke: {e!r}"

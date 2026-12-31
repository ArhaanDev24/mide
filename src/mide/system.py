"""Which kind of computer this is."""
import os
import sys


def system() -> str:
    return "windows" if os.name == "nt" else "mac" if sys.platform == "darwin" else "linux"

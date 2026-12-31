"""Small animations for the terminal. They run beside the model and never make it wait.

Nothing here moves when the output is not a terminal, when NO_COLOR is set, or with MIDE_NO_MOTION=1.
"""
from __future__ import annotations

import atexit
import math
import os
import queue
import random
import re
import shutil
import sys
import threading
import time

COLOUR = sys.stdout.isatty() and "NO_COLOR" not in os.environ
MOTION = COLOUR and not os.environ.get("MIDE_NO_MOTION") and os.environ.get("TERM") != "dumb"
ANSI = re.compile(r"\033\[[0-9;?]*[A-Za-z]")
BARS = "▁▂▃▄▅▆▇▆▅▄▃▂"


def out(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def lines(text: str) -> int:
    return text.count("\n")


if MOTION:
    atexit.register(out, "\033[?25h")  # whatever happens, the cursor comes back


class Wave:
    """A contour line that moves while something takes time, with a few words beside it."""

    def __init__(self):
        self.text, self.thread, self.stop_, self.lock = "", None, threading.Event(), threading.Lock()

    def show(self, text: str) -> None:
        self.text = text
        if not MOTION:
            return
        if not self.thread:
            self.stop_.clear()
            out("\033[?25l")
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def _run(self) -> None:
        t = 0.0
        while not self.stop_.is_set():
            t += 0.07
            line = "".join(BARS[min(11, max(0, int(3 + 2.6 * math.sin(i * .62 - t * 4.2) + 1.8 * math.sin(i * .27 + t * 1.7))))] for i in range(16))
            room = shutil.get_terminal_size((80, 24)).columns - 22  # a line that wraps could not be cleared again
            with self.lock:
                if not self.stop_.is_set():
                    out(f"\r\033[K  \033[38;5;246m{line}\033[0m  \033[2m{self.text[:max(0, room)]}\033[0m")
            self.stop_.wait(0.07)

    def hide(self) -> None:
        if self.thread:
            self.stop_.set()
            self.thread.join()
            self.thread = None
            out("\r\033[K\033[?25h")


class Writer:
    """Writes text word by word on a thread of its own. If more arrives than it can write, it stops being slow."""

    def __init__(self):
        self.jobs: queue.Queue = queue.Queue()
        if MOTION:
            threading.Thread(target=self._run, daemon=True).start()

    def write(self, text: str) -> None:
        if MOTION:
            self.jobs.put(text)
        else:
            out(text)

    def _run(self) -> None:
        while True:
            text = self.jobs.get()
            try:
                for part in re.split(r"(?<=\s)(?=\S)", text):
                    out(part)
                    if self.jobs.qsize() < 2 and ANSI.sub("", part).strip():
                        time.sleep(0.022)
            finally:
                self.jobs.task_done()

    def finish(self) -> None:
        if MOTION:
            self.jobs.join()


def dissolve(text: str, up: int) -> None:
    """Go back `up` lines, strike the text through, and let it fall apart until nothing is left there."""
    if not MOTION:
        return
    out(f"\033[{up}A\r\033[J\033[?25l")
    rows, rng = ANSI.sub("", text).split("\n"), random.Random(3)
    order = [(r, c) for r, row in enumerate(rows) for c, x in enumerate(row) if x.strip()]
    rng.shuffle(order)
    grid, n = [list(r) for r in rows], len(rows)

    def draw(code: str) -> None:
        out("\n".join(f"\033[K\033[{code}m{''.join(r)}\033[0m" for r in grid) + (f"\033[{n - 1}A" if n > 1 else "") + "\r")
    draw("9;2")
    time.sleep(0.35)
    frames = 11
    for f in range(frames):
        for r, c in order[len(order) * f // frames: len(order) * (f + 1) // frames]:
            grid[r][c] = " "
        for r, c in order[len(order) * (f + 1) // frames: len(order) * (f + 2) // frames]:
            grid[r][c] = rng.choice("·.˙")
        draw("2")
        time.sleep(0.04)
    out("\033[J\033[?25h")


def unroll(text: str, pause: float = 0.028) -> None:
    """Print a block one line after the other."""
    for row in text.split("\n"):
        out(row + "\n")
        if MOTION:
            time.sleep(pause)

"""Append-only, hash-chained log.

The chain makes edits, deletions and reordering detectable. It cannot detect the whole file being
rewritten, or its tail being cut off, unless `head` is also stored somewhere the writer can't reach.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

GENESIS = "0" * 64


def _digest(prev: str, body: dict) -> str:
    return hashlib.sha256((prev + json.dumps(body, sort_keys=True)).encode()).hexdigest()


class AuditLog:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.entries: list[dict] = []
        self.head = GENESIS
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size:
                ok, message = verify(self.path)
                if not ok:
                    raise ValueError(f"refusing to append to a damaged log: {message}")
                self.entries = [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines()]
                self.head = self.entries[-1]["hash"]

    def write(self, event: str, **data) -> dict:
        body = {"seq": len(self.entries), "time": time.time(), "event": event, "data": data}
        entry = {**body, "prev": self.head, "hash": _digest(self.head, body)}
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
                f.flush()
        self.entries.append(entry)
        self.head = entry["hash"]
        return entry


def verify(path: str | Path, expected_head: str | None = None) -> tuple[bool, str]:
    prev, n = GENESIS, 0
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        try:
            e = json.loads(line)
            body = {k: e[k] for k in ("seq", "time", "event", "data")}
            if e["prev"] != prev or e["seq"] != n - 1 or e["hash"] != _digest(prev, body):
                return False, f"chain broken at line {n}"
        except (json.JSONDecodeError, KeyError, TypeError):
            return False, f"unreadable entry at line {n}"
        prev = e["hash"]
    if expected_head and prev != expected_head:
        return False, "head does not match: entries are missing or replaced"
    return True, f"{n} entries intact, head {prev}"

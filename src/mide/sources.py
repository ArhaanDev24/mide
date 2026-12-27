"""Give everything that enters a conversation an ID, and work out which of them led to a given step.

IDs are SHA-256 hashes. A source's ID depends on its exact text, so the same document always gets the same
ID and any edit changes it. Each reasoning step's ID also covers the step before it, which chains them.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


def make_id(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        b = p.encode()
        h.update(len(b).to_bytes(8, "big") + b)  # lengths, so moving text between parts changes the ID
    return h.hexdigest()


@dataclass
class Source:
    kind: str  # message | document | reply
    name: str
    text: str

    @property
    def id(self) -> str:
        return make_id(self.kind, self.name, self.text)

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "name": self.name}


def _words(t: str) -> list[str]:
    return re.findall(r"[\w@.+-]*\w", t.lower())


def overlap(step: str, source: str) -> float:
    """Share of the step's three-word runs that appear in the source."""
    a, b = _words(step), _words(source)
    if len(a) < 3:
        return float(" ".join(a) in " ".join(b)) if a else 0.0
    runs = lambda w: {tuple(w[i:i + 3]) for i in range(len(w) - 2)}
    x = runs(a)
    return len(x & runs(b)) / len(x) if x else 0.0


def trace(step: str, sources: list[Source], how_likely) -> list[dict]:
    """Rank sources by how much each one made the step likely.

    `how_likely(without)` returns the step's mean log-probability with one source left out, or with everything
    when `without` is None. A source caused the step to the degree that removing it makes the step surprising.
    """
    if not sources:
        return []
    full = how_likely(None)
    rows = []
    for s in sources:
        drop = max(0.0, full - how_likely(s))
        rows.append({**s.to_dict(), "drop": round(drop, 3), "overlap": round(overlap(step, s.text), 3)})
    total = sum(r["drop"] for r in rows)
    for r in rows:
        r["share"] = round(r["drop"] / total, 3) if total > 0.02 else 0.0
    return sorted(rows, key=lambda r: (r["share"], r["overlap"]), reverse=True)

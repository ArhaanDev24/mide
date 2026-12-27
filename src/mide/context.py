"""Maps every chunk to its exact token span in the model's context."""
from __future__ import annotations

from .types import Chunk


class LedgerError(RuntimeError):
    pass


class Ledger:
    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self._next_id = 0

    @property
    def end(self) -> int:
        return self.chunks[-1].end if self.chunks else 0

    def commit(self, start: int, end: int, text: str, kind: str, turn: int = 0,
               source: str = "model") -> Chunk:
        if start != self.end:
            raise LedgerError(f"chunk starts at {start}, context ends at {self.end}")
        if end <= start:
            raise LedgerError("empty chunk")
        chunk = Chunk(self._next_id, start, end, text, kind, turn, source)
        self._next_id += 1  # ids are never reused, so audit entries stay unambiguous
        self.chunks.append(chunk)
        return chunk

    def get(self, chunk_id: int) -> Chunk:
        for c in self.chunks:
            if c.id == chunk_id:
                return c
        raise LedgerError(f"no chunk {chunk_id}")

    def truncate_from(self, chunk_id: int) -> list[Chunk]:
        """Drop a chunk and everything after it: later text was conditioned on it."""
        i = self.chunks.index(self.get(chunk_id))
        dropped, self.chunks = self.chunks[i:], self.chunks[:i]
        return dropped

    def last(self) -> Chunk | None:
        return self.chunks[-1] if self.chunks else None

    def clean_text(self, limit_chars: int = 1200) -> str:
        """Recent model-written text, for monitors and the bridge model."""
        return "".join(c.text for c in self.chunks if c.generated)[-limit_chars:]

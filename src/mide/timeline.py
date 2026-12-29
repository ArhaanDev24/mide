"""Every reply as a tree of steps. A fork shares the steps before it and goes its own way after.

A step's ID is a hash of its text and of every step before it, so two lines that begin the same share the
same nodes without anyone keeping count.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

from .types import ANSWER, REASONING, TOOL_CALL, TOOL_RESULT, Chunk


@dataclass
class Step:
    id: str
    parent: str
    text: str
    kind: str
    source: str
    turn: int = 0
    tokens: list[int] = field(default_factory=list)
    note: dict = field(default_factory=dict)   # scores, votes, entropy, what it replaced
    causes: list[dict] = field(default_factory=list)  # sources behind what it replaced, strongest first

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("tokens")
        d["note"] = {**self.note, "cut": [{k: v for k, v in c.items() if k != "tokens"} for c in self.note.get("cut", [])]}
        return d


@dataclass
class Line:
    """One way a reply went."""
    messages: list[dict]
    documents: list
    path: list[str] = field(default_factory=list)
    label: str = "First run"
    status: str = "running"
    reason: str = ""
    answer: str = ""
    forked_at: str | None = None   # the last step it shares with the line it came from
    came_from: int | None = None
    ended_by: list[dict] = field(default_factory=list)  # a flagged step nothing replaced
    made: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in ("path", "label", "status", "reason", "answer", "forked_at", "came_from", "made")}
        return {**d, "ended_by": [{k: v for k, v in c.items() if k != "tokens"} for c in self.ended_by]}


@dataclass
class Turn:
    """One message and every line that answers it."""
    text: str
    names: list[str]           # attached documents
    thinking: bool
    seed: int
    history: list[dict]        # the conversation as it was before this message
    sources: list
    chain: list[tuple[int, int]] = field(default_factory=list)  # the (message, line) pairs that led here
    steps: dict[str, Step] = field(default_factory=dict)
    lines: list[Line] = field(default_factory=list)
    shown: int = 0             # the line that counts as what was said

    def add(self, chunks: list[Chunk], line: Line, causes: list[dict] = ()) -> None:
        """Bring a line up to date with what the engine holds. Steps already known are left as they are."""
        before, path = None, []
        for c in chunks:
            if not c.hash:
                continue
            if c.hash not in self.steps:
                self.steps[c.hash] = Step(c.hash, before or "", c.text, c.kind, c.source, c.turn, list(c.tokens), c.note,
                                          list(causes) if c.note.get("cut") else [])
            path.append(c.hash)
            before = c.hash
        line.path = path

    def prefix(self, line: int, step: str) -> list[Chunk]:
        """The steps before `step`, ready to replay. What a tool returned stays: there is nothing to think again there."""
        path = self.lines[line].path
        out = []
        for h in path[:path.index(step) + (self.steps[step].kind == TOOL_RESULT)]:
            s = self.steps[h]
            out.append(Chunk(0, 0, 0, s.text, s.kind, s.turn, s.source, tokens=s.tokens, note=s.note))
        return out

    def to_dict(self) -> dict:
        return {"text": self.text, "chain": self.chain, "documents": self.names, "shown": self.shown, "lines": [x.to_dict() for x in self.lines],
                "steps": {k: s.to_dict() for k, s in self.steps.items()}}


def replacement(step: Step, text: str | None, original: int | None) -> Chunk | None:
    """What stands in for `step` on a new line: the person's words, a flagged original, or nothing yet."""
    if original is not None:
        c = step.note["cut"][original]
        return Chunk(0, 0, 0, c["text"], c["kind"], step.turn, "kept", tokens=c["tokens"], note={"cut": []})
    if text:
        lead = "" if step.kind == ANSWER else " "
        # Words can stand in for a thought or a reply, not for an action or for what a file says.
        kind = {TOOL_CALL: ANSWER, TOOL_RESULT: REASONING}.get(step.kind, step.kind)
        return Chunk(0, 0, 0, lead + text.strip(), kind, step.turn, "user", note={"cut": []})
    return None

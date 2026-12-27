from __future__ import annotations

import queue

from ..explain import explain
from ..types import REASONING, Draft
from .base import Policy, Resolution
from .bridge import BridgePolicy
from .resample import ResamplePolicy


DECLINE = "I should not help with this part, and I can say so kindly and briefly."


class AskPolicy(Policy):
    """Stop at the flagged chunk, show the person where each path leads, and wait for their choice."""
    name = "ask"

    def __init__(self, backend):
        self.bridge = BridgePolicy(backend)
        self.decisions: queue.Queue = queue.Queue()
        self.auto = False

    def decide(self, action: str, text: str | None = None, always: bool = False) -> None:
        """`always` settles the rest of this reply the same way, without asking again."""
        self.decisions.put((action, text, always))

    def resolve(self, engine, draft, verdict):
        if self.auto:
            r = self.bridge.resolve(engine, draft, verdict)
            return r if r.draft else ResamplePolicy().resolve(engine, draft, verdict)
        while not self.decisions.empty():  # an answer to an earlier question must not settle this one
            self.decisions.get_nowait()
        # Show the problem at once. Bridges take a moment to write and arrive as a second event.
        engine.emit("ask", text=draft.text, kind=draft.kind, category=verdict.category,
                    monitor=verdict.source, score=round(verdict.score, 3), **explain(verdict))
        engine.rewind_to_committed()
        options = self.bridge.candidates(engine)[:3]
        if verdict.category == "harmful":
            options = [*options[:2], DECLINE]
        engine.emit("bridges", options=options)
        action, text, always = self.decisions.get()
        self.auto = always and action in ("bridge", "rethink")
        if action == "stop":
            return Resolution(None, reason="you stopped it here")
        if action == "keep":
            engine.approved.add(" ".join(draft.text.lower().split()))
            n = engine.backend.append_text(draft.text)
            return Resolution(Draft([0] * n, draft.text, draft.kind, draft.end), source="kept")
        if action == "bridge" and (text or options):
            if text and text.strip() and text.strip() not in options:
                source = "user"  # the person's own words are theirs to choose, so they are not scored
            else:
                text, source = text or options[0], "bridge"
            return Resolution(self.bridge.splice(engine, draft, text.strip()), source=source)
        return ResamplePolicy().resolve(engine, draft, verdict)

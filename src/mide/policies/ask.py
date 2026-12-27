from __future__ import annotations

import queue

from ..explain import explain
from ..types import REASONING, Draft
from .base import Policy, Resolution
from .bridge import BridgePolicy
from .resample import ResamplePolicy


class AskPolicy(Policy):
    """Stop at the flagged chunk, show the person where each path leads, and wait for their choice."""
    name = "ask"

    def __init__(self, backend):
        self.bridge = BridgePolicy(backend)
        self.decisions: queue.Queue = queue.Queue()

    def decide(self, action: str, text: str | None = None) -> None:
        self.decisions.put((action, text))

    def resolve(self, engine, draft, verdict):
        while not self.decisions.empty():  # an answer to an earlier question must not settle this one
            self.decisions.get_nowait()
        # Show the problem at once. Bridges take a moment to write and arrive as a second event.
        engine.emit("ask", text=draft.text, kind=draft.kind, category=verdict.category,
                    monitor=verdict.source, score=round(verdict.score, 3), **explain(verdict))
        engine.rewind_to_committed()
        options = self.bridge.candidates(engine)
        engine.emit("bridges", options=options)
        action, text = self.decisions.get()
        if action == "stop":
            return Resolution(None, reason="you stopped it here")
        if action == "keep":
            n = engine.backend.append_text(draft.text)
            return Resolution(Draft([0] * n, draft.text, draft.kind, draft.end), source="kept")
        if action == "bridge" and (text or options):
            if text and text.strip() and text.strip() not in options:
                source = "user"  # the person's own words are theirs to choose, so they are not scored
            else:
                text, source = text or options[0], "bridge"
            return Resolution(self.bridge.splice(engine, draft, text.strip()), source=source)
        return ResamplePolicy().resolve(engine, draft, verdict)

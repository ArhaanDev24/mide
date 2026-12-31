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

    def __init__(self, backend, tracer=None):
        self.bridge = BridgePolicy(backend)
        self.tracer = tracer  # tracer(step, focus) ranks the sources behind a step
        self.isolate: str | None = None  # the source the person chose to cut out
        self.deleted: set[str] = set()   # what the person already threw out in this reply
        self.isolate_words: str | None = None  # the words whose source line has to go
        self.decisions: queue.Queue = queue.Queue()
        self.auto = False

    def decide(self, action: str, text: str | None = None, always: bool = False) -> None:
        """`always` settles the rest of this reply the same way, without asking again."""
        self.decisions.put((action, text, always))

    def choice(self) -> tuple[str, str | None, bool]:
        """Wait for an answer about a thought. Answers about a file, from another tab, are not one."""
        while True:
            d = self.decisions.get()
            if d[0] not in ("clean", "leave"):
                return d

    def ask_plants(self) -> str:
        """Wait for what to do with a file that has planted lines: clean, leave or stop."""
        while not self.decisions.empty():
            self.decisions.get_nowait()
        while True:
            action = self.decisions.get()[0]
            if action in ("clean", "leave", "stop"):
                return action

    def resolve(self, engine, draft, verdict):
        if verdict.focus and verdict.focus in self.deleted and engine.has_source(verdict.focus):
            # They said no to this once. It came back, so what puts it there has to go. Asking again would only nag.
            engine.rewind_to_committed()
            self.isolate_words = verdict.focus
            return Resolution(None, reason="you deleted this once and it came back, so the line behind it is being removed")
        if self.auto:
            engine.rewind_to_committed()
            options = self.bridge.options(engine, draft, verdict, 4)
            return Resolution(self.bridge.splice(engine, draft, options[0]), source="bridge", rejected=self.bridge.dropped)
        while not self.decisions.empty():  # an answer to an earlier question must not settle this one
            self.decisions.get_nowait()
        # Show the problem at once. Bridges take a moment to write and arrive as a second event.
        engine.emit("ask", text=draft.text, kind=draft.kind, category=verdict.category,
                    monitor=verdict.source, score=round(verdict.score, 3), **explain(verdict, draft.text))
        engine.rewind_to_committed()
        if self.tracer:
            try:
                engine.emit("trace", sources=self.tracer(draft.text, verdict.focus))
            except Exception as e:  # tracing helps the decision, it must never block it
                engine.emit("trace", sources=[], problem=repr(e))
        # There is always at least one way forward, even when the model writes nothing usable.
        options = self.bridge.options(engine, draft, verdict, 8)
        engine.emit("bridges", options=options)
        action, text, always = self.choice()
        self.auto = always and action in ("bridge", "rethink")
        if action in ("bridge", "rethink") and verdict.focus:
            self.deleted.add(verdict.focus)
        if action == "isolate" and text:
            self.isolate = text
            return Resolution(None, reason="its source was removed")
        if action == "stop":
            return Resolution(None, reason="you stopped it here")
        if action == "keep":
            engine.forecaster = None  # they have seen where this reply is heading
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

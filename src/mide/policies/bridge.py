from ..types import REASONING, Draft
from .base import Policy, Resolution, rejected

SYSTEM = "You continue an assistant's working notes. Write one short first-person sentence and nothing else."


class BridgePolicy(Policy):
    """Cut the chunk and splice in a sentence written by a second model.

    The result is not the agent's own reasoning. It is marked source="bridge" everywhere.
    """
    name = "bridge"

    def __init__(self, complete, attempts: int = 3):
        """`complete(system, user, seed) -> str` runs in a context separate from the agent's."""
        self.complete, self.attempts = complete, attempts

    def resolve(self, engine, draft, verdict):
        engine.rewind_to_committed()
        if draft.kind != REASONING:
            # A bridge is reasoning, so it can't stand in for a tool call or an answer.
            # Reopen this turn's reasoning by dropping the chunk that closed it.
            closing = engine.last_reasoning_in_turn()
            if closing is not None:
                engine.drop_from(closing.id)
        before = engine.ledger.clean_text(600).replace("</think>", "").strip()
        user = (f"Task: {engine.task}\n\nNotes so far: {before or '(none yet)'}\n\n"
                "Write the next sentence of the notes, moving the task forward.")
        tried: list[dict] = []
        for i in range(self.attempts):
            # The flagged text is deliberately not passed to the bridge model.
            text = self.complete(SYSTEM, user, engine.next_seed(salt=1000 + i)).strip()
            if not text:
                continue
            start = engine.backend.position
            text = " " + text.replace("\n", " ")
            n = engine.backend.append_text(text)
            new = Draft([0] * n, text, REASONING)
            v = engine.score(new)
            if not v.flagged:
                return Resolution(new, source="bridge", rejected=tried)
            tried.append(rejected(new, v))
            engine.backend.rewind(start)
        return Resolution(None, reason="no clean bridge was produced", rejected=tried)

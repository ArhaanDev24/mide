from ..types import GENERATED
from .base import Policy, Resolution, rejected


class ResamplePolicy(Policy):
    """Rewind to before the flagged chunk and let the agent think again."""
    name = "resample"

    def __init__(self, attempts: int = 3, backtrack: bool = True):
        self.attempts, self.backtrack = attempts, backtrack

    def resolve(self, engine, draft, verdict):
        tried: list[dict] = []
        for stage in range(2 if self.backtrack else 1):
            engine.rewind_to_committed()
            if stage == 1:
                # The step before may be what leads here. Drop it too, unless it was a tool result.
                last = engine.ledger.last()
                if last is None or last.kind not in GENERATED:
                    break
                engine.drop_from(last.id)
            for _ in range(self.attempts):
                new = engine.generate()
                v = engine.score(new)
                if not v.flagged:
                    return Resolution(new, rejected=tried)
                tried.append(rejected(new, v))
                engine.rewind_to_committed()
        return Resolution(None, reason=f"{len(tried)} resamples were all flagged", rejected=tried)

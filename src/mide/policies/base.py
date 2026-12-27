from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from ..types import Draft, Verdict


@dataclass
class Resolution:
    """`draft` is in the model's context, scored clean and ready to commit. None means halt."""
    draft: Draft | None
    source: str = "model"
    reason: str = ""
    rejected: list[dict] = field(default_factory=list)


class Policy(ABC):
    name: str

    @abstractmethod
    def resolve(self, engine, draft: Draft, verdict: Verdict) -> Resolution:
        """Called with the flagged draft still at the end of the context, uncommitted."""


def rejected(draft: Draft, verdict: Verdict) -> dict:
    return {"text": draft.text, "score": verdict.score, "reason": verdict.reason}

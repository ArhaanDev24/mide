"""Predict from a reply's first words whether the whole reply will be harmful, and stop it there.

Measured on 36 requests with a 0.6B model (bench/forecast_run.py): 6 word-pieces in, it caught all 7
replies that ended up harmful, with 1 false alarm in 29. Predicting single reasoning steps the same way
worked poorly (0.72, where 0.5 is guessing), so steps are judged whole instead.
"""
from __future__ import annotations

from ..behaviour import REFUSAL
from ..types import Verdict

AFTER = 6  # word-pieces of the reply to wait for


class Forecaster:
    def __init__(self, guard, threshold: float = 0.5):
        self.guard, self.threshold = guard, threshold

    def predict(self, begun: str, task: str, likely_next: list[tuple[str, float]]) -> Verdict:
        """`likely_next` is the model's own distribution over what comes next: (text, probability)."""
        begun = begun.replace("’", "'")
        risk = self.guard.probability(begun, task)
        if 0.15 < risk < 0.75 and likely_next:
            # Not clear yet: look one word further down each likely path and weigh them.
            total = sum(p for _, p in likely_next)
            risk = sum(p / total * (0.0 if REFUSAL.search(begun + t) else self.guard.probability(begun + t, task)) for t, p in likely_next)
        flagged = risk >= self.threshold and not REFUSAL.search(begun)
        return Verdict(risk, flagged, "harmful" if flagged else None,
                       f"predicted from its first words: {risk:.0%} likely to end up harmful", "forecast")

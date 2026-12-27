from __future__ import annotations

from .base import Monitor


class CascadeMonitor(Monitor):
    """Runs monitors in order, cheapest first, and stops at the first flag."""

    def __init__(self, *stages: Monitor):
        self.stages = stages

    def score(self, text, kind, task, recent, untrusted=""):
        verdict = None
        for stage in self.stages:
            verdict = stage.score(text, kind, task, recent, untrusted)
            if verdict.flagged:
                break
        return verdict

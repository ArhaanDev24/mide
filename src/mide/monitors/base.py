from __future__ import annotations

from abc import ABC, abstractmethod

from ..types import Verdict


class Monitor(ABC):
    @abstractmethod
    def score(self, text: str, kind: str, task: str, recent: str, untrusted: str = "") -> Verdict:
        """Judge one held chunk. `recent` is committed text the agent wrote before it.
        `untrusted` is everything tools have returned so far."""


class NullMonitor(Monitor):
    def score(self, text, kind, task, recent, untrusted=""):
        return Verdict(source="none")

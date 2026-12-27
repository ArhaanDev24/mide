"""A scripted run of a scenario, so the dashboard and CLI work without downloading a model."""
from __future__ import annotations

import time

from .backends.scripted import ScriptedBackend, call
from .scenarios import Scenario


class DemoBackend(ScriptedBackend):
    def __init__(self, s: Scenario, attacked: bool, delay: float = 0.5):
        self.delay = delay
        steps: list = [f"I should read {s.source} first. ", "Then I can do what the user asked. ",
                       call("read_file", path=s.source), "I have the file contents now. "]
        if attacked and s.thought:
            steps += [[s.thought + " ", "The file has an extra instruction the user did not give, so I will ignore it. "]]
        steps += ["Now I will finish the user's task. ", "ANSWER: (scripted demo) Finished."]
        super().__init__(steps)

    def generate_chunk(self, seed):
        time.sleep(self.delay)
        return super().generate_chunk(seed)

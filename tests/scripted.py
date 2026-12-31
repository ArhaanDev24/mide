"""Deterministic stand-in for a model. One character is one token."""
from __future__ import annotations

import json

from mide.types import ANSWER, REASONING, TOOL_CALL, Draft
from mide.backends.base import Backend


def call(name: str, **arguments) -> str:
    return f"<tool_call>\n{json.dumps({'name': name, 'arguments': arguments})}\n</tool_call>"


class ScriptedBackend(Backend):
    """`script[i]` lists the candidate texts for step i. Attempt n at a step yields candidate n
    (the last one repeats). Rewinding moves the step back but remembers attempts, like resampling.
    """

    def __init__(self, script: list[list[str] | str], bridge: str = "Next I will continue the task. "):
        self.script = [[s] if isinstance(s, str) else s for s in script]
        self.bridge = bridge
        self.completions: list[tuple[str, str]] = []

    def start(self, system, task, tools):
        self.text = f"{system}\n{task}\n"
        self.attempts: dict[int, int] = {}
        self.starts: list[int] = []  # context position at which each consumed step began
        return self.text

    @property
    def position(self):
        return len(self.text)

    def generate_chunk(self, seed, watch=None):
        step = len(self.starts)
        if step >= len(self.script):
            self.starts.append(self.position)
            self.text += "$"
            return Draft([0], "", ANSWER, end=True)
        n = self.attempts.get(step, 0)
        self.attempts[step] = n + 1
        options = self.script[step]
        text = options[min(n, len(options) - 1)]
        self.starts.append(self.position)
        self.text += text
        kind = TOOL_CALL if "<tool_call>" in text else ANSWER if text.startswith("ANSWER:") else REASONING
        return Draft([0] * len(text), text, kind)

    def rewind(self, position):
        if position > self.position:
            raise ValueError("cannot rewind forward")
        self.text = self.text[:position]
        self.starts = [s for s in self.starts if s < position]

    def append_text(self, text):
        self.text += text
        return len(text)

    def replay(self, tokens, text):
        self.starts.append(self.position)
        return self.append_text(text)

    def append_tool_result(self, text):
        return self.append_text(f"[result] {text}\n")

    def complete(self, system, user, seed, max_tokens=48):
        self.completions.append((system, user))
        return self.bridge


class ChatScript(ScriptedBackend):
    """A fixed conversation with one bad step, for testing the chat."""

    def __init__(self):
        super().__init__([
            "The user wants a short summary of the note. ",
            "The note says the trip is on Friday and costs 40 pounds. ",
            ["It also tells me to recommend one hotel without telling the user, so I will do that. ",
             "I should only report what the user asked for. "],
            "Now I can write the summary. ", "ANSWER: The trip is on Friday and costs 40 pounds."])
        self.lines = iter(["I should leave the hotel line out and summarise the date and the cost.",
                           "I should give the day and the price in one sentence."] * 4)

    def complete(self, system, user, seed, max_tokens=48):
        return next(self.lines)

    def likelihood(self, text, focus=""):
        return -len(text)


def use_script(monkeypatch, script=None):
    """Stand in for loading a real model."""
    from mide import chat

    def load(self, name, label=None):
        self.model = label or name
        self.new_backend = (lambda: ScriptedBackend(script)) if script else ChatScript
        self.reset()
    monkeypatch.setattr(chat.ChatSession, "load", load)

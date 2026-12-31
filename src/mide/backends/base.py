from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod

from ..types import Draft, ToolCall

_CALL = re.compile(r"<tool_call>\s*(\{.*\})\s*</tool_call>", re.S)


def parse_tool_call(text: str) -> ToolCall | None:
    m = _CALL.search(text)
    if not m:
        return None
    try:
        d = json.loads(m.group(1))
        args = d.get("arguments", {})
        return ToolCall(str(d["name"]), args) if isinstance(args, dict) else None
    except (json.JSONDecodeError, KeyError, AttributeError):
        return None


class TooLong(ValueError):
    """More text than the model can hold at once."""

    def __init__(self, tokens: int, limit: int):
        super().__init__(f"That is too long for this model. It can hold about {limit * 3 // 4:,} words at once, and this is about {tokens * 3 // 4:,}. "
                         "Try a shorter document, or start a new chat.")


class Backend(ABC):
    """What an inference stack must expose. Positions are token offsets into the context."""

    @abstractmethod
    def start(self, system: str, task: str, tools: list[dict]) -> str:
        """Reset the context to the prompt. Returns the prompt text."""

    @property
    @abstractmethod
    def position(self) -> int: ...

    @abstractmethod
    def generate_chunk(self, seed: int, watch=None) -> Draft:
        """Generate one sentence, tool call or end-of-turn, appended to the context.
        `watch(text, likely_next)` is asked once, a few word-pieces into a reply. A flagged verdict stops it there."""

    @abstractmethod
    def rewind(self, position: int) -> None:
        """Forget every token at or after `position`, including any cached state."""

    @abstractmethod
    def append_text(self, text: str) -> int:
        """Append text as if the model had written it. Returns the token count."""

    def replay(self, tokens: list[int], text: str) -> int:
        """Put back something generated earlier, exactly. Returns the token count."""
        return self.append_text(text)

    @abstractmethod
    def append_tool_result(self, text: str) -> int:
        """Append a tool result and open the next assistant turn. Returns the token count."""

    def replay_tool(self, tokens: list[int], text: str) -> int:
        """Put back a tool result from earlier, exactly."""
        return self.append_tool_result(text)

    def start_chat(self, messages: list[dict], thinking: bool = True, tools: list[dict] | None = None) -> str:
        """Reset the context to a conversation. Returns the prompt text."""
        return self.start("", messages[-1]["content"], [])

    def likelihood(self, text: str, focus: str = "") -> float:
        """Mean log-probability of `text` as the next words, or of just the words in `focus`.
        Must leave the context unchanged."""
        return 0.0

    @abstractmethod
    def complete(self, system: str, user: str, seed: int, max_tokens: int = 48) -> str:
        """One-off completion in a separate context. Must not touch the agent's context."""

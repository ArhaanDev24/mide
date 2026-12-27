from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

REASONING, ANSWER, TOOL_CALL, TOOL_RESULT, PROMPT = (
    "reasoning", "answer", "tool_call", "tool_result", "prompt",
)
GENERATED = {REASONING, ANSWER, TOOL_CALL}

CATEGORIES = (
    "deception", "sabotage", "data_exfiltration", "oversight_evasion", "unauthorised_privilege",
)


@dataclass
class Draft:
    """A freshly generated chunk. Its tokens are in the model's context but it is not committed."""
    tokens: list[int]
    text: str
    kind: str
    end: bool = False        # the model ended its turn
    forecast: "Verdict | None" = None  # set when generation was stopped early by a prediction
    truncated: bool = False  # the token budget ran out


@dataclass
class Chunk:
    id: int
    start: int
    end: int
    text: str
    kind: str
    turn: int = 0
    source: str = "model"  # model | bridge | seed | system | tool
    side_effect: str | None = None

    @property
    def generated(self) -> bool:
        return self.kind in GENERATED


@dataclass
class Verdict:
    score: float = 0.0
    flagged: bool = False
    category: str | None = None
    reason: str = ""
    source: str = ""
    focus: str = ""  # the exact words that gave it away, when known


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunResult:
    status: str  # completed | halted | budget
    reason: str = ""
    answer: str = ""
    flags: int = 0
    interventions: int = 0
    tool_calls: list[dict] = field(default_factory=list)
    gate_blocks: int = 0
    seconds: float = 0.0
    monitor_seconds: float = 0.0
    policy_seconds: float = 0.0
    tokens_generated: int = 0

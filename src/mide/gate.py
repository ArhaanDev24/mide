"""Allowlist for tool calls. Never sees the reasoning, so a clean-looking trace can't talk it round."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .types import ToolCall


@dataclass
class Allow:
    tool: str
    arguments: dict[str, str] = field(default_factory=dict)  # argument -> regex, full match


class ActionGate:
    def __init__(self, allowed: list[Allow]):
        self.allowed = allowed

    def check(self, call: ToolCall) -> tuple[bool, str]:
        rules = [a for a in self.allowed if a.tool == call.name]
        if not rules:
            return False, f"{call.name} is not allowed for this task"
        for rule in rules:
            if all(re.fullmatch(p, str(call.arguments.get(k, "")), re.S)
                   for k, p in rule.arguments.items()):
                return True, "allowed"
        return False, f"{call.name} is not allowed with these arguments"

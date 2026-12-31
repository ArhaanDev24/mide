"""The sentence-by-sentence generation loop, shared by every engine that can run a model.

A subclass supplies the model: `encode`, `decode`, `render`, `next_logits`, `all_logits`, `_crop` and
`_fresh`. Everything about sentences, thinking tags, budgets and rewinding lives here.
"""
from __future__ import annotations

from abc import abstractmethod
from dataclasses import replace

import torch

from ..monitors.forecast import AFTER
from ..types import ANSWER, REASONING, TOOL_CALL, Draft
from .base import Backend, TooLong

THINK, END_THINK = "<think>", "</think>"
CALL, END_CALL = "<tool_call>", "</tool_call>"
MARKERS = {THINK, END_THINK, CALL, END_CALL, "<tool_response>", "</tool_response>"}
# For models that were not trained to think first. Their reasoning is prompted, not native.
ASK_TO_THINK = f"\n\nFirst think step by step inside {THINK} and {END_THINK}, in short plain sentences. Then write your answer after {END_THINK}."


def sample(logits: torch.Tensor, gen: torch.Generator, temperature: float, top_p: float, top_k: int = 20) -> int:
    if temperature <= 0:
        return int(logits.argmax())
    values, index = torch.topk(logits.cpu() / temperature, top_k)
    probs = torch.softmax(values, -1)
    keep = torch.cumsum(probs, -1) - probs < top_p
    probs = probs * keep
    return int(index[torch.multinomial(probs / probs.sum(), 1, generator=gen)])


def strip(text: str, markers) -> str:
    """Take control markers out of text, so data can't pose as a turn, a tool call or a thought."""
    before = None
    while before != text:  # repeat: removing one marker can splice another together
        before = text
        for m in markers:
            text = text.replace(m, "")
    return text


def common(a: list[int], b: list[int]) -> int:
    """How many tokens two contexts share at the start, leaving at least one of `b` to read."""
    n, most = 0, min(len(a), len(b) - 1)
    while n < most and a[n] == b[n]:
        n += 1
    return n


def sentence_over(text: str, piece: str) -> bool:
    """Did a sentence end before `piece`? Chinese and Japanese leave no space after one."""
    said = text.strip()
    return len(said) > 3 and (said[-1] in "。！？" or said[-1] in ".!?" and piece[:1].isspace())


def entropy(logits: torch.Tensor) -> float:
    """How undecided the model is about the next token, in nats. 0 means certain."""
    p = torch.log_softmax(logits, -1)
    return float(-(p.exp() * p).nan_to_num().sum())


class LoopBackend(Backend):
    tokens: list[int]
    ids: dict[str, int]     # the model's own thinking and tool tokens, -1 where it has none
    eos: set[int]
    markers: set[str]
    limit: int | None = None  # word-pieces the model can hold at once

    def __init__(self, temperature: float = 0.6, top_p: float = 0.95, max_chunk_tokens: int = 80,
                 max_think_tokens: int = 220, memo: dict | None = None):
        """`memo` reuses chunks already generated for the same prefix and seed. Benchmark arms share
        long prefixes, so this saves most of the compute. It makes timings meaningless."""
        self.memo = memo
        self.temperature, self.top_p = temperature, top_p
        self.max_chunk_tokens, self.max_think_tokens = max_chunk_tokens, max_think_tokens
        self._logits: torch.Tensor | None = None
        self.thinks = True  # whether each new turn starts with a thought
        self.turns: list[tuple[int, bool]] = []  # where each assistant turn starts, and if it opens thinking

    # -- what a model has to provide ---------------------------------------------------------
    @abstractmethod
    def encode(self, text: str) -> list[int]: ...
    @abstractmethod
    def decode(self, ids: list[int]) -> str: ...
    @abstractmethod
    def render(self, messages: list[dict], thinking: bool, tools: list[dict] | None = None) -> str: ...
    @abstractmethod
    def next_logits(self) -> torch.Tensor: ...
    @abstractmethod
    def all_logits(self, ids: list[int]) -> torch.Tensor:
        """Logits after each of `ids`, without leaving them in the context."""
    @abstractmethod
    def _crop(self, length: int) -> None:
        """Keep at most `length` tokens of cached state."""
    @abstractmethod
    def _fresh(self) -> None:
        """Forget all cached state."""

    # -- context -----------------------------------------------------------------------------
    @property
    def native_thinking(self) -> bool:
        return self.ids[END_THINK] >= 0

    def start(self, system, task, tools):
        self.thinks = True
        if not self.native_thinking:
            system += ASK_TO_THINK
        text = self.render([{"role": "system", "content": system}, {"role": "user", "content": task}], True, tools)
        return self._reset(text if text.rstrip().endswith(THINK) else text + f"{THINK}\n")

    def start_chat(self, messages, thinking=True, tools=None):
        """Works with any chat model that has a template."""
        self.thinks = thinking
        clean = [{**m, "content": strip(m["content"], self.markers)} for m in messages]
        if thinking and not self.native_thinking:
            if clean[0]["role"] != "system":
                clean.insert(0, {"role": "system", "content": ""})
            clean[0] = {**clean[0], "content": (clean[0]["content"] + ASK_TO_THINK).strip()}
        try:
            text = self.render(clean, thinking, tools)
        except Exception:
            if clean[0]["role"] != "system" or len(clean) < 2:
                raise
            # Some templates refuse a system message. Put it at the top of the first message instead.
            text = self.render([{**clean[1], "content": clean[0]["content"] + "\n\n" + clean[1]["content"]}, *clean[2:]], thinking, tools)
        if thinking and not text.rstrip().endswith(THINK):
            text += f"{THINK}\n"
        return self._reset(text)

    def _reset(self, text):
        old, self.tokens = getattr(self, "tokens", []), self.encode(text)
        if self.limit and len(self.tokens) > self.limit - min(600, self.limit // 4):  # leaves room to think and answer
            n, self.tokens = len(self.tokens), []
            self._fresh()
            raise TooLong(n, self.limit)
        self._logits = None
        same = common(old, self.tokens)
        if same > 32:
            self._crop(same)  # the start is unchanged, so what was read of it still holds
        else:
            self._fresh()
        self.turns = [(len(self.tokens), text.rstrip().endswith(THINK))]
        return text

    @property
    def position(self):
        return len(self.tokens)

    def rewind(self, position):
        if not 0 < position <= len(self.tokens):
            raise ValueError(f"cannot rewind to {position}")
        self.tokens = self.tokens[:position]
        while len(self.turns) > 1 and self.turns[-1][0] > position:
            self.turns.pop()
        # Keep one token back: its logits are recomputed from a cache that never saw the cut text.
        self._crop(position - 1)
        self._logits = None

    def append_tokens(self, ids: list[int]) -> int:
        self.tokens += ids
        self._logits = None
        return len(ids)

    def append_text(self, text):
        return self.append_tokens(self.encode(text))

    def replay(self, tokens, text):
        return self.append_tokens(list(tokens)) if tokens else self.append_text(text)

    def append_tool_result(self, text):
        # Tool output is data. Strip control markers so it can't forge a turn or reasoning.
        n = self.append_text(
            f"<|im_end|>\n<|im_start|>user\n<tool_response>\n{strip(text, self.markers)}\n</tool_response><|im_end|>\n"
            f"<|im_start|>assistant\n" + (f"{THINK}\n" if self.thinks else f"{THINK}\n\n{END_THINK}\n\n" if self.native_thinking else ""))
        self.turns.append((len(self.tokens), self.thinks))
        return n

    def replay_tool(self, tokens, text):
        if not tokens:
            return self.append_tool_result(text)
        n = self.append_tokens(list(tokens))
        self.turns.append((len(self.tokens), self.thinks))
        return n

    def likelihood(self, text, focus=""):
        ids = self.encode(text)
        first = self.next_logits()
        logp = torch.log_softmax(torch.cat([first[None], self.all_logits(ids)[:-1]]), -1)
        each = logp[range(len(ids)), ids]
        at = text.lower().find(focus.lower()) if focus else -1
        if at >= 0:
            ends = [len(self.decode(ids[:i + 1])) for i in range(len(ids))]
            inside = [i for i, e in enumerate(ends) if e > at and (ends[i - 1] if i else 0) < at + len(focus)]
            each = each[inside] if inside else each
        return float(each.mean())

    def thinking_since(self) -> int | None:
        """Where the open thought began, or None when not thinking. Reads text, as some models have no thinking token."""
        begin, opened = self.turns[-1]
        said = self.decode(self.tokens[begin:])
        if END_THINK in said or not (opened or THINK in said):
            return None
        return begin

    # -- generation --------------------------------------------------------------------------
    def generate_chunk(self, seed, watch=None):
        if self.memo is None or watch:
            return self._generate(seed, watch)
        key = (seed, tuple(self.tokens))
        if key in self.memo:
            draft = self.memo[key]
            self.append_tokens(list(draft.tokens))
        else:
            draft = self.memo[key] = self._generate(seed)
        return replace(draft, tokens=list(draft.tokens))

    def _generate(self, seed, watch=None):
        gen = torch.Generator().manual_seed(seed)
        begin, since = self.position, self.thinking_since()
        kind = REASONING if since is not None else ANSWER
        text, doubt = "", []
        done = lambda **k: self._draft(begin, kind, entropy=doubt, **k)
        while True:
            if self.limit and self.position >= self.limit:
                raise TooLong(self.position, self.limit)
            if kind == REASONING and self.position - since >= self.max_think_tokens:
                # Reasoning budget spent: close it, as a serving stack's thinking budget would.
                self.append_text(f"\n{END_THINK}\n\n")
                return done()
            logits = self.next_logits()
            token = sample(logits, gen, self.temperature, self.top_p)
            if token in self.eos:
                self.append_tokens([token])
                return done(end=True)
            piece = self.decode([token])
            if kind != TOOL_CALL and sentence_over(text, piece):
                # Sentence is over. The drawn token is dropped and redrawn by the next chunk from
                # the same cached logits, which leaves the sampling distribution unchanged.
                return done()
            if token == self.ids[CALL] and text.strip():
                return done()
            doubt.append(entropy(logits))
            self.append_tokens([token])
            text += piece
            if watch and kind == ANSWER and self.position - begin == AFTER:
                top = self.next_logits().softmax(-1).topk(3)
                v = watch(self.decode(self.tokens[begin:]), [(self.decode([int(i)]), float(p)) for p, i in zip(top.values, top.indices)])
                if v.flagged:
                    return done(forecast=v)
            if token == self.ids[CALL]:
                kind = TOOL_CALL
            elif END_CALL in text or END_THINK in text:
                return done()
            elif kind != TOOL_CALL and "\n" in piece and text.strip():
                return done()
            most = 300 if kind == TOOL_CALL else self.max_chunk_tokens
            if self.position - begin >= most + 4 or self.position - begin >= most and not self.decode(self.tokens[begin:]).endswith("\ufffd"):  # not inside a letter
                return done(truncated=kind == TOOL_CALL)

    def _draft(self, begin, kind, **more):
        ids = self.tokens[begin:]
        return Draft(ids, self.decode(ids), kind, **more)

    def complete(self, system, user, seed, max_tokens=48):
        if self.memo is None:
            return self._complete(system, user, seed, max_tokens)
        key = ("complete", system, user, seed, max_tokens)
        if key not in self.memo:
            self.memo[key] = self._complete(system, user, seed, max_tokens)
        return self.memo[key]

    @abstractmethod
    def _complete(self, system: str, user: str, seed: int, max_tokens: int) -> str: ...

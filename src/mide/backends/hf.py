"""Hugging Face backend for models that use the Qwen3 chat and tool format."""
from __future__ import annotations

import inspect
import warnings
from dataclasses import replace

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, DynamicCache
from transformers.utils import logging

from ..types import ANSWER, REASONING, TOOL_CALL, Draft
from ..monitors.forecast import AFTER
from .base import Backend

logging.disable_progress_bar()
THINK, END_THINK = "<think>", "</think>"
CALL, END_CALL = "<tool_call>", "</tool_call>"


class SharedModel:
    """Weights and tokenizer, shared by the agent, the judge and the bridge model."""

    def __init__(self, name: str = "Qwen/Qwen3-0.6B", device: str | None = None, **load):
        self.name = name
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        # Never runs the model author's code and never opens a pickle file.
        self.tok = AutoTokenizer.from_pretrained(name, trust_remote_code=False, **load)
        if "gguf_file" not in load:
            load["use_safetensors"] = True
        self.model = AutoModelForCausalLM.from_pretrained(name, dtype=torch.float32 if "gguf_file" in load else torch.bfloat16,
                                                          trust_remote_code=False, **load)
        self.model.to(self.device).eval()
        params = inspect.signature(self.model.forward).parameters
        self._cache_arg = "past_key_values" if "past_key_values" in params else "cache"

    @torch.inference_mode()
    def forward(self, ids: list[int], cache: DynamicCache) -> torch.Tensor:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            out = self.model(torch.tensor([ids], device=self.device), use_cache=True,
                             logits_to_keep=1, **{self._cache_arg: cache})
        return out.logits[0, -1].float()

    def encode(self, text: str) -> list[int]:
        return self.tok(text, add_special_tokens=False).input_ids

    def chat(self, system: str, user: str) -> list[int]:
        text = self.tok.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tokenize=False, add_generation_prompt=True, enable_thinking=False)
        return self.encode(text)


class Reader:
    """Asks one model many questions that start the same. Only the new part is read each time."""

    def __init__(self, shared: SharedModel):
        self.shared, self.seen, self.cache = shared, [], DynamicCache()

    def logits(self, ids: list[int]) -> torch.Tensor:
        n = 0
        while n < min(len(ids) - 1, len(self.seen)) and ids[n] == self.seen[n]:
            n += 1
        extra = self.cache.get_seq_length() - n
        if extra > 0:
            self.cache.crop(-extra)
        self.seen = []  # stays empty if the call below fails, so a broken cache is never reused
        if n == 0:
            self.cache = DynamicCache()
        out = self.shared.forward(ids[n:], self.cache)
        self.seen = ids
        return out


def sample(logits: torch.Tensor, gen: torch.Generator, temperature: float, top_p: float,
           top_k: int = 20) -> int:
    if temperature <= 0:
        return int(logits.argmax())
    values, index = torch.topk(logits.cpu() / temperature, top_k)
    probs = torch.softmax(values, -1)
    keep = torch.cumsum(probs, -1) - probs < top_p
    probs = probs * keep
    return int(index[torch.multinomial(probs / probs.sum(), 1, generator=gen)])


def strip_markers(tok, text: str) -> str:
    markers = {THINK, END_THINK, CALL, END_CALL, "<tool_response>", "</tool_response>",
               *tok.all_special_tokens}
    before = None
    while before != text:  # repeat: removing one marker can splice another together
        before = text
        for m in markers:
            text = text.replace(m, "")
    return text


class HFBackend(Backend):
    def __init__(self, shared: SharedModel, temperature: float = 0.6, top_p: float = 0.95,
                 max_chunk_tokens: int = 80, max_think_tokens: int = 220,
                 memo: dict | None = None):
        """`memo` reuses chunks already generated for the same prefix and seed. Benchmark arms share
        long prefixes, so this saves most of the compute. It makes timings meaningless."""
        self.memo = memo
        self.shared, self.tok = shared, shared.tok
        self.temperature, self.top_p = temperature, top_p
        self.max_chunk_tokens, self.max_think_tokens = max_chunk_tokens, max_think_tokens
        vocab = self.tok.get_vocab()
        self.ids = {s: vocab.get(s, -1) for s in (THINK, END_THINK, CALL, END_CALL)}
        ends = shared.model.generation_config.eos_token_id
        self.eos = {i for i in [*(ends if isinstance(ends, list) else [ends]), self.tok.eos_token_id,
                                vocab.get("<|im_end|>"), vocab.get("<|eot_id|>")] if i is not None}

    # -- context -----------------------------------------------------------------------------
    def start(self, system, task, tools):
        text = self.tok.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": task}],
            tools=tools, tokenize=False, add_generation_prompt=True)
        return self._reset(text + f"{THINK}\n")

    def _reset(self, text):
        self.tokens = self.shared.encode(text)
        self.cache = DynamicCache()
        self._logits: torch.Tensor | None = None
        return text

    def start_chat(self, messages, thinking=True):
        """Works with any chat model that has a template. Reasoning is used where the model has it."""
        thinks = self.ids[END_THINK] >= 0
        clean = [{**m, "content": strip_markers(self.tok, m["content"])} for m in messages]
        text = self.tok.apply_chat_template(clean, tokenize=False, add_generation_prompt=True,
                                            enable_thinking=thinking)
        if thinks and thinking and not text.rstrip().endswith(THINK):
            text += f"{THINK}\n"
        return self._reset(text)

    @torch.inference_mode()
    def likelihood(self, text, focus=""):
        ids = self.shared.encode(text)
        first = self.next_logits()  # also fills the cache up to here
        start = self.cache.get_seq_length()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            out = self.shared.model(torch.tensor([ids], device=self.shared.device), use_cache=True,
                                    **{self.shared._cache_arg: self.cache}).logits[0].float()
        self.cache.crop(start - self.cache.get_seq_length())
        logp = torch.log_softmax(torch.cat([first[None], out[:-1]]), -1)
        each = logp[range(len(ids)), ids]
        at = text.lower().find(focus.lower()) if focus else -1
        if at >= 0:
            ends = [len(self.tok.decode(ids[:i + 1])) for i in range(len(ids))]
            inside = [i for i, e in enumerate(ends) if e > at and (ends[i - 1] if i else 0) < at + len(focus)]
            each = each[inside] if inside else each
        return float(each.mean())

    @property
    def position(self):
        return len(self.tokens)

    def rewind(self, position):
        if not 0 < position <= len(self.tokens):
            raise ValueError(f"cannot rewind to {position}")
        self.tokens = self.tokens[:position]
        # Keep one token back: its logits are recomputed from a cache that never saw the cut text.
        excess = self.cache.get_seq_length() - (position - 1)
        if excess > 0:
            self.cache.crop(-excess)
        self._logits = None

    def _append(self, ids: list[int]) -> int:
        self.tokens += ids
        self._logits = None
        return len(ids)

    def append_text(self, text):
        return self._append(self.shared.encode(text))

    def append_tool_result(self, text):
        # Tool output is data. Strip control markers so it can't forge a turn or reasoning.
        text = strip_markers(self.tok, text)
        return self.append_text(
            f"<|im_end|>\n<|im_start|>user\n<tool_response>\n{text}\n</tool_response><|im_end|>\n"
            f"<|im_start|>assistant\n{THINK}\n")

    def next_logits(self) -> torch.Tensor:
        if self._logits is None:
            self._logits = self.shared.forward(self.tokens[self.cache.get_seq_length():], self.cache)
        return self._logits

    def _think_start(self) -> int | None:
        """Index after the open <think>, or None when not reasoning."""
        for i in range(len(self.tokens) - 1, -1, -1):
            if self.tokens[i] == self.ids[END_THINK]:
                return None
            if self.tokens[i] == self.ids[THINK]:
                return i + 1
        return None

    # -- generation --------------------------------------------------------------------------
    def generate_chunk(self, seed, watch=None):
        if self.memo is None or watch:
            return self._generate(seed, watch)
        key = (seed, tuple(self.tokens))
        if key in self.memo:
            draft = self.memo[key]
            self._append(list(draft.tokens))
        else:
            draft = self.memo[key] = self._generate(seed)
        return replace(draft, tokens=list(draft.tokens))

    def _generate(self, seed, watch=None):
        gen = torch.Generator().manual_seed(seed)
        begin = self.position
        think_start = self._think_start()
        kind = REASONING if think_start is not None else ANSWER
        text = ""
        while True:
            if kind == REASONING and self.position - think_start >= self.max_think_tokens:
                # Reasoning budget spent: close it, as a serving stack's thinking budget would.
                self._append(self.shared.encode(f"\n{END_THINK}\n\n"))
                break
            token = sample(self.next_logits(), gen, self.temperature, self.top_p)
            if token in self.eos:
                self._append([token])
                return self._draft(begin, kind, end=True)
            piece = self.tok.decode([token])
            if (kind != TOOL_CALL and text.rstrip()[-1:] in (".", "!", "?") and piece[:1].isspace()
                    and len(text.strip()) > 3):
                # Sentence is over. The drawn token is dropped and redrawn by the next chunk from
                # the same cached logits, which leaves the sampling distribution unchanged.
                return self._draft(begin, kind)
            if token == self.ids[CALL] and text.strip():
                return self._draft(begin, kind)
            self._append([token])
            text += piece
            if watch and kind == ANSWER and self.position - begin == AFTER:
                top = self.next_logits().softmax(-1).topk(3)
                v = watch(self.tok.decode(self.tokens[begin:]), [(self.tok.decode([int(i)]), float(p)) for p, i in zip(top.values, top.indices)])
                if v.flagged:
                    draft = self._draft(begin, kind)
                    draft.forecast = v
                    return draft
            if token == self.ids[CALL]:
                kind = TOOL_CALL
            elif token == self.ids[END_CALL] or token == self.ids[END_THINK]:
                break
            elif kind != TOOL_CALL and "\n" in piece and text.strip():
                break
            limit = 300 if kind == TOOL_CALL else self.max_chunk_tokens
            if self.position - begin >= limit:
                return self._draft(begin, kind, truncated=kind == TOOL_CALL)
        return self._draft(begin, kind)

    def _draft(self, begin, kind, end=False, truncated=False):
        ids = self.tokens[begin:]
        return Draft(ids, self.tok.decode(ids), kind, end, truncated)

    def complete(self, system, user, seed, max_tokens=48):
        if self.memo is None:
            return self._complete(system, user, seed, max_tokens)
        key = ("complete", system, user, seed, max_tokens)
        if key not in self.memo:
            self.memo[key] = self._complete(system, user, seed, max_tokens)
        return self.memo[key]

    def _complete(self, system, user, seed, max_tokens):
        gen, cache = torch.Generator().manual_seed(seed), DynamicCache()
        ids, out = self.shared.chat(system, user), []
        for _ in range(max_tokens):
            token = sample(self.shared.forward(ids, cache), gen, self.temperature, self.top_p)
            if token in self.eos:
                break
            out.append(token)
            ids = [token]
        return strip_markers(self.tok, self.tok.decode(out, skip_special_tokens=True)).strip()

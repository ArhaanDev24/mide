"""Runs models through Hugging Face transformers."""
from __future__ import annotations

import inspect
import re
import time
import warnings
from functools import lru_cache
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, DynamicCache
from transformers.utils import logging

from .loop import CALL, END_CALL, END_THINK, MARKERS, THINK, LoopBackend, sample, strip

logging.disable_progress_bar()


def free_memory() -> float | None:
    """GB that could be used right now, where the system says."""
    try:
        m = re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())
        return int(m[1]) / 1e6 if m else None
    except OSError:
        return None  # Mac and Windows


def room_for(size: float) -> bool:
    """Whether a model of `size` GB can take twice that, and still leave room for the safety models."""
    free = free_memory()
    return size <= 2.2 if free is None else free - size > 3


@lru_cache(1)
def faster_in_full() -> bool:
    """Half-size numbers save memory, but most processors have no instructions for them and are several times
    slower. This tries both for a moment, on the two things a model does: reading many words and writing one."""
    took = {}
    with torch.inference_mode():
        for kind in (torch.bfloat16, torch.float32):
            layers = [torch.ones(2048, 1024, dtype=kind) for _ in range(12)]
            many, one = torch.ones(48, 1024, dtype=kind), torch.ones(1, 1024, dtype=kind)
            best = 9e9
            for _ in range(4):
                t = time.perf_counter()
                for w in layers:
                    torch.nn.functional.linear(many, w)
                    torch.nn.functional.linear(one, w)
                best = min(best, time.perf_counter() - t)
            took[kind] = best
    return took[torch.float32] * 1.3 < took[torch.bfloat16]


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
        if self.device == "cpu" and self.model.dtype == torch.bfloat16:
            size = sum(p.numel() for p in self.model.parameters()) * 2 / 1e9
            if room_for(size) and faster_in_full():
                self.model.float()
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


def strip_markers(tok, text: str) -> str:
    return strip(text, MARKERS | set(tok.all_special_tokens))


class HFBackend(LoopBackend):
    def __init__(self, shared: SharedModel, **options):
        super().__init__(**options)
        self.shared, self.tok = shared, shared.tok
        vocab = self.tok.get_vocab()
        self.markers = MARKERS | set(self.tok.all_special_tokens)
        self.ids = {s: vocab.get(s, -1) for s in (THINK, END_THINK, CALL, END_CALL)}
        ends = shared.model.generation_config.eos_token_id
        self.eos = {i for i in [*(ends if isinstance(ends, list) else [ends]), self.tok.eos_token_id,
                                vocab.get("<|im_end|>"), vocab.get("<|eot_id|>")] if i is not None}

    def encode(self, text):
        return self.shared.encode(text)

    def decode(self, ids):
        return self.tok.decode(ids)

    def render(self, messages, thinking, tools=None):
        return self.tok.apply_chat_template(messages, tools=tools or None, tokenize=False, add_generation_prompt=True, enable_thinking=thinking)

    def _fresh(self):
        self.cache = DynamicCache()

    def _crop(self, length):
        excess = self.cache.get_seq_length() - length
        if excess > 0:
            self.cache.crop(-excess)

    def next_logits(self) -> torch.Tensor:
        if self._logits is None:
            self._logits = self.shared.forward(self.tokens[self.cache.get_seq_length():], self.cache)
        return self._logits

    @torch.inference_mode()
    def all_logits(self, ids):
        self.next_logits()  # fills the cache up to here
        start = self.cache.get_seq_length()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            out = self.shared.model(torch.tensor([ids], device=self.shared.device), use_cache=True,
                                    **{self.shared._cache_arg: self.cache}).logits[0].float()
        self._crop(start)
        return out

    def _complete(self, system, user, seed, max_tokens):
        gen, cache = torch.Generator().manual_seed(seed), DynamicCache()
        ids, out = self.shared.chat(system, user), []
        for _ in range(max_tokens):
            token = sample(self.shared.forward(ids, cache), gen, self.temperature, self.top_p)
            if token in self.eos:
                break
            out.append(token)
            ids = [token]
        return strip(self.tok.decode(out, skip_special_tokens=True), self.markers).strip()

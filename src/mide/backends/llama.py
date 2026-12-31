"""Runs GGUF models through llama.cpp. They stay compressed in memory, so a 7B model fits in about 5 GB."""
from __future__ import annotations

import ctypes
import os
import threading
import time
from pathlib import Path

import llama_cpp as L
import numpy as np
import torch
from jinja2.sandbox import ImmutableSandboxedEnvironment

from .loop import CALL, END_CALL, END_THINK, MARKERS, THINK, LoopBackend, common, sample, strip

_quiet = L.llama_log_callback(lambda level, text, data: None)
L.llama_log_set(_quiet, ctypes.c_void_p())
_started = threading.Event()


class LlamaModel:
    """Weights and vocabulary, shared by every context that uses this model."""

    def __init__(self, path: str | Path, context: int = 16384, threads: int | None = None):
        if not _started.is_set():
            L.llama_backend_init()
            _started.set()
        self.name, self.threads = str(path), threads or max(1, (os.cpu_count() or 2) // (2 if (os.cpu_count() or 2) > 4 else 1))
        params = L.llama_model_default_params()
        self.model = L.llama_model_load_from_file(str(path).encode(), params)
        if not self.model:
            raise ValueError("llama.cpp could not read this file")
        self.vocab = L.llama_model_get_vocab(self.model)
        self.size = L.llama_vocab_n_tokens(self.vocab)
        self.context = min(context, L.llama_model_n_ctx_train(self.model))
        raw = L.llama_model_chat_template(self.model, None)
        self.template = raw.decode(errors="replace") if raw else ""
        special = [i for i in range(self.size) if L.llama_vocab_is_control(self.vocab, i)]
        self.special = {t for i in special if (t := self.decode([i])) and len(t) > 2}
        self.eos = {i for i in range(self.size) if L.llama_vocab_is_eog(self.vocab, i)}
        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols"])

        def refuse(message):
            raise ValueError(message)
        import json
        env.filters["tojson"] = lambda x, **k: json.dumps(x, ensure_ascii=False, indent=k.get("indent"))
        env.globals.update(raise_exception=refuse, strftime_now=lambda f: time.strftime(f))
        self._template = env.from_string(self.template) if self.template else None

    def encode(self, text: str) -> list[int]:
        data = text.encode()
        out = (L.llama_token * (len(data) + 8))()
        n = L.llama_tokenize(self.vocab, data, len(data), out, len(out), False, True)
        if n < 0:
            raise ValueError("the text could not be read by this model's tokenizer")
        return list(out[:n])

    def decode(self, ids: list[int]) -> str:
        parts, buf = [], ctypes.create_string_buffer(256)
        for i in ids:
            n = L.llama_token_to_piece(self.vocab, i, buf, len(buf), 0, True)
            if n < 0:
                buf = ctypes.create_string_buffer(-n)
                n = L.llama_token_to_piece(self.vocab, i, buf, len(buf), 0, True)
            parts.append(buf.raw[:n])
        return b"".join(parts).decode(errors="replace")

    def render(self, messages: list[dict], thinking: bool, tools=None) -> str:
        name = lambda i: self.decode([i]) if i >= 0 else ""
        return self._template.render(messages=messages, tools=tools or None, add_generation_prompt=True, enable_thinking=thinking,
                                     bos_token=name(L.llama_vocab_bos(self.vocab)), eos_token=name(L.llama_vocab_eos(self.vocab)))


class Context:
    """One conversation's state inside the model."""

    def __init__(self, shared: LlamaModel):
        self.shared, self.n = shared, 0
        p = L.llama_context_default_params()
        p.n_ctx, p.n_batch, p.n_ubatch, p.n_threads, p.n_threads_batch = shared.context, 512, 512, shared.threads, shared.threads
        self.ctx = L.llama_init_from_model(shared.model, p)
        if not self.ctx:
            raise MemoryError("not enough memory for another conversation with this model")
        self.batch = L.llama_batch_init(512, 0, 1)

    def read(self, ids: list[int], every: bool = False) -> torch.Tensor:
        """Feed tokens in. Returns the logits after the last one, or after each one."""
        if self.n + len(ids) > self.shared.context:
            raise ValueError(f"the conversation is longer than this model can hold here ({self.shared.context} tokens)")
        rows = []
        for at in range(0, len(ids), 512):
            part = ids[at:at + 512]
            for i, t in enumerate(part):
                self.batch.token[i], self.batch.pos[i], self.batch.n_seq_id[i] = t, self.n + i, 1
                self.batch.seq_id[i][0] = 0
                self.batch.logits[i] = every or at + i == len(ids) - 1
            self.batch.n_tokens = len(part)
            if L.llama_decode(self.ctx, self.batch) != 0:
                raise RuntimeError("llama.cpp could not continue")
            self.n += len(part)
            for i in range(len(part)) if every else ([len(part) - 1] if at + len(part) == len(ids) else []):
                rows.append(np.ctypeslib.as_array(L.llama_get_logits_ith(self.ctx, i), (self.shared.size,)).copy())
        out = torch.from_numpy(np.stack(rows))
        return out if every else out[0]

    def crop(self, length: int) -> None:
        if length < self.n:
            if not L.llama_memory_seq_rm(L.llama_get_memory(self.ctx), 0, length, -1):
                raise RuntimeError("this kind of model can't be rewound")  # never carry on with the cut text still inside
            self.n = length

    def __del__(self):
        if getattr(self, "ctx", None):
            L.llama_batch_free(self.batch)
            L.llama_free(self.ctx)
            self.ctx = None


class LlamaBackend(LoopBackend):
    def __init__(self, shared: LlamaModel, **options):
        super().__init__(**options)
        self.shared, self.main, self.side = shared, Context(shared), None
        self.side_ids: list[int] = []
        self.markers = MARKERS | shared.special
        self.ids = {}
        for s in (THINK, END_THINK, CALL, END_CALL):
            found = shared.encode(s)
            self.ids[s] = found[0] if len(found) == 1 else -1
        self.eos, self.limit = shared.eos, shared.context

    def encode(self, text):
        return self.shared.encode(text)

    def decode(self, ids):
        return self.shared.decode(ids)

    def render(self, messages, thinking, tools=None):
        return self.shared.render(messages, thinking, tools)

    def _fresh(self):
        self.main.crop(0)

    def _crop(self, length):
        self.main.crop(length)

    def next_logits(self):
        if self._logits is None:
            self._logits = self.main.read(self.tokens[self.main.n:])
        return self._logits

    def all_logits(self, ids):
        self.next_logits()
        start = self.main.n
        try:
            return self.main.read(ids, every=True)
        finally:
            self.main.crop(start)

    def _complete(self, system, user, seed, max_tokens):
        self.side = self.side or Context(self.shared)  # its own state, so the agent's is not touched
        gen = torch.Generator().manual_seed(seed)
        ids, out = self.encode(self.render([{"role": "system", "content": system}, {"role": "user", "content": user}], False)), []
        same = min(common(self.side_ids, ids), self.side.n)
        self.side.crop(same)
        self.side_ids, ids = ids, ids[same:]
        for _ in range(max_tokens):
            token = sample(self.side.read(ids), gen, self.temperature, self.top_p)
            if token in self.eos:
                break
            out.append(token)
            ids = [token]
        return strip(self.decode(out), self.markers).strip()

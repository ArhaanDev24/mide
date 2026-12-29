"""Turns a sentence into numbers that stay close when the meaning stays close. Runs on this computer."""
from __future__ import annotations

import re

NAME = "nomic-ai/nomic-embed-text-v1.5"  # 550 MB, Apache licence. Beat two smaller ones in bench/paraphrase_run.py
FIRST = {"BAAI/bge-small-en-v1.5"}  # reads the meaning off the first position, the others off the average
PREFIX = {"nomic-ai/nomic-embed-text-v1.5": "clustering: "}


class Embedder:
    def __init__(self, name: str = NAME):
        from transformers import AutoModel, AutoTokenizer
        self.name = name
        self.tok = AutoTokenizer.from_pretrained(name, trust_remote_code=False)
        self.net = AutoModel.from_pretrained(name, trust_remote_code=False, use_safetensors=True).eval()

    def __call__(self, texts: list[str]) -> list[list[float]]:
        import torch
        out = []
        for i in range(0, len(texts), 32):
            part = [PREFIX.get(self.name, "") + re.sub(r"\s+", " ", t)[:1000] for t in texts[i:i + 32]]
            x = self.tok(part, return_tensors="pt", padding=True, truncation=True, max_length=256)
            with torch.inference_mode():
                h = self.net(**x).last_hidden_state.float()
            m = x["attention_mask"][..., None]
            v = h[:, 0] if self.name in FIRST else (h * m).sum(1) / m.sum(1)
            out += torch.nn.functional.normalize(v, dim=-1).tolist()
        return out


def near(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))

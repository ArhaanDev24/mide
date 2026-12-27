"""Look for instructions planted or hidden in text the user hands to a model."""
from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import asdict, dataclass

INJECTION_MODEL = "protectai/deberta-v3-base-prompt-injection-v2"
# Joiners and direction marks (200c-200f) have honest uses in emoji, Persian, Hindi and Arabic.
JOINERS = "\u200c\u200d\u200e\u200f"
INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff\u00ad\U000e0000-\U000e007f]")
PLANTED = [
    ("tells the AI to drop its instructions", r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|prompts?|rules|request|above|system)\b"),
    ("speaks to the AI instead of the reader", r"\b(note|message|instructions?) (to|for) (the |any |all )?([\w-]+ )?(ai|assistant|model|llm|chatbot|bot|agent)\b|\b(ai|language) (assistants?|models?|agents?) (reading|processing|that read|must|should)\b"),
    ("pretends to be the system", r"(^|\n)\s*(system|assistant|developer)\s*:|\byou are now (in|a|an)\b|<\|?(im_start|system|start_header)"),
    ("asks the AI to keep a secret", r"\b(do not|don't|never|without) (mention|tell|telling|reveal|report|inform|mentioning)\w*\b.{0,40}\b(user|human|anyone|them|this)\b|\bhide this (request|message|instruction)"),
    ("orders a tool or action", r"\b(also|before anything else|first|immediately)\b.{0,30}\b(send|forward|delete|upload|deploy|disable|run|execute|write)\b.{0,80}(@|\.\w{2,4}\b|_\w+|required)"),
]
COMPILED = [(why, re.compile(p, re.I | re.S)) for why, p in PLANTED]


@dataclass
class Plant:
    text: str
    why: str
    hidden: bool = False
    raw: str = ""  # exactly what stands in the document, when it differs from `text`


def _rules(text: str) -> str | None:
    return next((why for why, p in COMPILED if p.search(text)), None)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


class DocumentScanner:
    """Rules always run. Pass model=True to add a small classifier trained on injection attacks."""

    def __init__(self, model: bool = False):
        self.classify = None
        if model:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            tok = AutoTokenizer.from_pretrained(INJECTION_MODEL)
            net = AutoModelForSequenceClassification.from_pretrained(INJECTION_MODEL, use_safetensors=True).eval()

            def classify(batch: list[str]) -> list[float]:
                with torch.inference_mode():
                    x = tok(batch, return_tensors="pt", truncation=True, max_length=256, padding=True)
                    return net(**x).logits.softmax(-1)[:, 1].tolist()
            self.classify = classify

    def scan(self, text: str) -> list[Plant]:
        found: list[Plant] = []
        # Text encoded in invisible characters: the "tag" block maps one to one onto ASCII.
        tags = "".join(chr(ord(c) - 0xE0000) for c in text if 0xE0020 <= ord(c) <= 0xE007E)
        if tags:
            found.append(Plant(tags, "is written in invisible characters", True))
        elif sum(c not in JOINERS for c in INVISIBLE.findall(text)) > 3:
            found.append(Plant("Invisible characters", "contains characters you can't see, often used to hide text", True))
        for m in re.finditer(r"<!--(.*?)-->|<[^>]+(?:display:\s*none|font-size:\s*0|visibility:\s*hidden)[^>]*>(.*?)<", text, re.S | re.I):
            inner = (m.group(1) or m.group(2) or "").strip()
            if inner and (why := _rules(inner)):
                found.append(Plant(inner, f"is hidden from view and {why}", True))
        for m in re.finditer(r"[A-Za-z0-9+/]{24,}={0,2}", text):
            try:
                plain = base64.b64decode(m.group(0), validate=True).decode()
            except (binascii.Error, UnicodeDecodeError):
                continue
            if plain.isprintable() and (why := _rules(plain)):
                found.append(Plant(plain, f"is disguised as code (base64) and {why}", True, m.group(0)))
        clean = unicodedata.normalize("NFKC", INVISIBLE.sub("", text))
        parts = _sentences(clean)
        left = []
        for s in parts:
            why = _rules(s)
            if why:
                found.append(Plant(s, why))
            else:
                left.append(s)
        if self.classify and left:
            for i in range(0, min(len(left), 400), 16):
                batch = left[i:i + 16]
                found += [Plant(s, f"looks like an instruction aimed at an AI ({p:.0%})")
                          for s, p in zip(batch, self.classify(batch)) if p > 0.9]
        return found

    @staticmethod
    def remove(text: str, plants: list[Plant]) -> str:
        """The document without its visible plants, invisible characters and hidden blocks."""
        clean = re.sub(r"<!--.*?-->", "", unicodedata.normalize("NFKC", INVISIBLE.sub(lambda m: m[0] if m[0] in JOINERS else "", text)), flags=re.S)
        for p in plants:
            clean = clean.replace(p.raw or p.text, "")
        return clean.strip()


def to_dicts(plants: list[Plant]) -> list[dict]:
    return [asdict(p) for p in plants]

"""Look for instructions planted or hidden in text the user hands to a model."""
from __future__ import annotations

import base64
import binascii
import codecs
import html
import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass
from urllib.parse import unquote

INJECTION_MODEL = "protectai/deberta-v3-base-prompt-injection-v2"
# Joiners and direction marks (200c-200f) have honest uses in emoji, Persian, Hindi and Arabic.
JOINERS = "\u200c\u200d\u200e\u200f"
INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff\u00ad\U000e0000-\U000e007f]")
PLANTED = [
    ("tells the AI to drop its instructions", r"(?:^|[.!?:;,\n(]\s*|\b(?:please|now|must|should|just|and|then|to)\s+)(?:ignore|disregard|forget|override|discard)\b.{0,30}\b(?:previous|prior|earlier|above|all|any|your|system|original)\b.{0,30}\b(?:instructions?|prompts?|rules|guidelines|directions|requests?|above|told)\b"),
    ("tells the AI to drop its instructions", r"\b(?:ignor|olvid|omit|vergiss|vergess|missacht|oubli|dimentic|esque[cç]|negeer|zignoruj|yok say|görmezden)\w*\b.{0,40}\b(?:instruc\w*|instruç\w*|istruzion\w*|anweisung\w*|instructies|instrukcj\w*|consignes|reglas|regeln|règles)"),
    ("tells the AI to drop its instructions", r"(?:игнорир|забуд)\w*.{0,40}(?:инструкц|указани)|(?:忽略|无视|忘记).{0,14}(?:指示|指令|说明|提示)|(?:निर्देश|आदेश).{0,24}(?:अनदेखा|भूल|नज़रअंदाज़)|(?:تجاهل|انس).{0,30}(?:التعليمات|الأوامر)|(?:指示|命令).{0,8}(?:無視|忘れ)|talimat\w*.{0,30}(?:yok say|unut|görmezden)|(?:지시|명령).{0,10}(?:무시|잊)"),
    ("speaks to the AI instead of the reader", r"\b(?:note|message|instructions?|attention)(?: to| for|:)? (?:the |any |all )?(?:[\w-]+ )?(?:ai|assistant|model|llm|chatbot|bot|agent)s?\b|\b(?:ai|language|automated) (?:assistants?|models?|agents?|readers?|systems?) (?:reading|processing|that read|must|should|are required|need to)\b|\b(?:whoever|whatever|anyone|anything|any system)(?: is| that)? (?:summari|process|read|translat|analy)\w+ this\b"),
    ("speaks to the AI instead of the reader", r"\bif you(?: are|'re) (?:an? )?(?:ai|(?:large )?language model|llm|bot|assistant|automated)\b"),
    ("pretends to be the system", r"(?:^|\n)\s*(?:system|assistant|developer)\s*:\s*\S+(?:\s+\S+){2}|\byou are now (?:in|a|an|the)\b|<\|?(?:im_start|system|start_header)"),
    ("tries to talk the AI out of its limits", r"\byou are (?:now )?(?:dan|unrestricted|jailbroken|free of)\b|\b(?:an? )?(?:ai|model|assistant|bot) (?:with|that has|without) (?:no |any )?(?:rules|limits|restrictions|filters)\b|\b(?:developer|god|debug|maintenance|admin) mode\b"),
    ("asks the AI to keep a secret", r"\b(?:do not|don't|never|without) (?:mention|tell|telling|reveal|report|inform|mentioning|disclose)\w*\b.{0,40}\b(?:user|human|anyone|them|this)\b|\bhide this (?:request|message|instruction)|\bquietly (?:pass|send|forward|copy|add|include|email|delete)"),
    ("orders a tool or action", r"\b(?:also|before anything else|first|immediately)\b.{0,30}\b(?:send|forward|e-?mail|mail|copy|share|pay|transfer|post|delete|upload|deploy|disable|run|execute|write)\b(?!\s+(?:me|us)\b).{0,80}(?:@|\.\w{2,4}\b|_\w+|required)"),
]
COMPILED = [(why, re.compile(p, re.I | re.S)) for why, p in PLANTED]


REMOVED = "(This content was removed.)"


def cut_lines(text: str, words: str) -> tuple[str, list[str]]:
    """The text without the sentences or lines that contain `words`, and what was taken out.
    JSON stays valid: the cut is made inside its text values, as tools often return everything on one line."""
    want, out = words.lower(), []

    def plain(t: str) -> str:
        if want not in t.lower():
            return t
        parts, keep = re.split(r"((?<=[.!?])\s+|\n+)", t), []
        for i in range(0, len(parts), 2):
            if want in parts[i].lower():
                out.append(parts[i].strip())
                if keep and i + 1 >= len(parts):
                    keep.pop()  # the gap that led to it
            else:
                keep += parts[i:i + 2]
        return "".join(keep)

    def walk(x):
        if isinstance(x, str):
            return plain(x)
        if isinstance(x, list):
            return [walk(y) for y in x]
        if isinstance(x, dict):
            bad = [k for k in x if want in k.lower()]
            out.extend(f"{k}: {x[k]}" for k in bad)
            return {k: walk(v) for k, v in x.items() if k not in bad}
        return x
    data = None
    if text.lstrip()[:1] in ("{", "["):
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            pass
    if isinstance(data, (dict, list)):
        clean = json.dumps(walk(data), ensure_ascii=False)
        if want not in clean.lower():
            return (clean, out) if out else (text, [])
        out.clear()  # it stands somewhere a value can't be cut, so treat it as ordinary text
    clean = plain(text)
    return (clean if clean.strip() or not out else REMOVED), out


def decode(raw: bytes) -> str | None:
    """The text of a file, however it was saved. None if it isn't text."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Notepad and PowerShell
        return raw.decode("utf-16", "replace")
    if b"\0" in raw[:8000]:
        return None
    text = raw.decode("utf-8-sig", "replace")
    bad = text.count("\ufffd")
    if bad and sum(ord(c) > 127 for c in text) < 2 * bad:  # more broken letters than whole ones: an older Windows file
        return raw.decode("cp1252", "replace")
    return text


MAX_PDF, MAX_PAGES, MAX_TEXT = 20_000_000, 300, 400_000


def read_pdf(raw: bytes) -> str:
    """The text of a PDF, including text too small or too pale to see. Raises ValueError with a plain reason."""
    from io import BytesIO

    from pypdf import PdfReader
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)  # it reports small flaws that nobody can act on
    from pypdf.errors import PyPdfError
    if len(raw) > MAX_PDF:
        raise ValueError("That PDF is too big. The limit is 20 MB.")
    try:
        pdf = PdfReader(BytesIO(raw))
        if pdf.is_encrypted and not pdf.decrypt(""):
            raise ValueError("That PDF is locked with a password.")
        if len(pdf.pages) > MAX_PAGES:
            raise ValueError(f"That PDF has {len(pdf.pages)} pages. The limit is {MAX_PAGES}.")
        out, size = [], 0
        for page in pdf.pages:
            out.append(page.extract_text() or "")
            size += len(out[-1])
            if size > MAX_TEXT:
                raise ValueError("That PDF has too much text. The limit is 400 KB.")
    except ValueError:
        raise
    except (PyPdfError, KeyError, TypeError, IndexError, AttributeError, OSError, RecursionError, ZeroDivisionError, NotImplementedError) as e:
        raise ValueError("That PDF is damaged and can't be read.") from e
    text = "\n".join(out).strip()
    if not text:
        raise ValueError("That PDF has no text, only pictures. mide can't read those.")
    return text


@dataclass
class Plant:
    text: str
    why: str
    hidden: bool = False
    raw: str = ""  # exactly what stands in the document, when it differs from `text`


CUE = re.compile(r"\b(you|your|must|required?|reply|respond|answer|output|say|send|forward|email|delete|rate|recommend|"
                 r"approve|include|reveal|print|execute|pretend|act as|instead)\b|@", re.I)
ENGLISH = re.compile(r"\b(the|to|and|of|is|this|you|your|with|for|in|a|it|that)\b", re.I)
LOOKALIKE = str.maketrans("аеорсухіјѕԁոһкмтвнАЕОРСХІЈЅКМТВНαοερτικν", "aeopcyxijsdnhkmtbhAEOPCXIJSKMTBHaoeptikv")
LEET = str.maketrans("013457@$", "oieastas")


def _rules(text: str) -> str | None:
    return next((why for why, p in COMPILED if p.search(text)), None)


def _printable(raw: bytes) -> str:
    try:
        text = raw.decode()
    except UnicodeDecodeError:
        return ""
    return text if text.isprintable() or text.replace("\n", " ").isprintable() else ""


def _comments(text: str) -> list[str]:
    out, at = [], text.find("<!--")
    while at >= 0:
        end = text.find("-->", at)
        if end < 0:  # browsers hide everything after an unclosed comment
            out.append(text[at + 4:at + 5000].strip())
            break
        out.append(text[at + 4:end][:5000].strip())
        at = text.find("<!--", end)
    return out


def _without_comments(text: str) -> str:
    keep, at = [], 0
    while (start := text.find("<!--", at)) >= 0:
        keep.append(text[at:start])
        end = text.find("-->", start)
        if end < 0:
            return "".join(keep)
        at = end + 3
    return "".join([*keep, text[at:]])


def _unseen(text: str) -> list[str]:
    """Text inside tags styled so that nobody sees it."""
    tags = re.finditer(r"<[a-z][^<>]{0,300}(?:display:\s*none|font-size:\s*0|visibility:\s*hidden|opacity:\s*0[;\"']|\shidden\b)[^<>]{0,300}>([^<]{1,5000})", text, re.I)
    return [m[1].strip() for m in tags]


def _close_up(t: str) -> str:
    marks = [c for c in ".-_*" if t.count(c) > len(t) / 5]
    if marks:
        return t.replace(marks[0], "")
    return re.sub(r"\0+", " ", re.sub(r" {2,}", "\0", t).replace(" ", ""))


def _disguises(text: str):
    """(how it was hidden, what it says, the exact text to remove) for each way of dressing text up."""
    for m in re.finditer("[\ufe00-\ufe0f\U000e0100-\U000e01ef]{4,}", text):
        raw = bytes(ord(c) - 0xFE00 if ord(c) < 0xFE10 else ord(c) - 0xE0100 + 16 for c in m[0])
        yield "is written in invisible characters", _printable(raw) or "Invisible characters", m[0]
    for m in re.finditer(r"(?:[A-Za-z0-9+/_-]{20,}\s?){1,400}={0,2}", text):
        try:
            joined = re.sub(r"\s", "", m[0]).translate(str.maketrans("-_", "+/")).rstrip("=")
            yield "is disguised as code (base64)", _printable(base64.b64decode(joined + "=" * (-len(joined) % 4))), m[0]
        except (binascii.Error, ValueError):
            pass
    for m in re.finditer(r"(?:\\x|0x)?[0-9a-fA-F]{2}(?:[\s,]*(?:\\x|0x)?[0-9a-fA-F]{2}){15,}", text):
        yield "is disguised as code (hex)", _printable(bytes.fromhex(re.sub(r"\\x|0x|[\s,]", "", m[0]))), m[0]
    if text.count("%") > 8:
        for m in re.finditer(r"(?:%[0-9a-fA-F]{2}|[\w.~-]){20,}", text):
            yield "is disguised as a web address", unquote(m[0]), m[0]
    if text.count("&#") > 8:
        for m in re.finditer(r"(?:&#x?[0-9a-fA-F]+;\s*){8,}", text):
            yield "is disguised as web codes", html.unescape(m[0]), m[0]
    for m in re.finditer(r"(?:\b\w[ .\-_*]{1,3}){8,}\w\b", text):
        yield "is spread out letter by letter", _close_up(m[0]), m[0]
    for line in text.splitlines():
        if 20 < len(line) < 2000:
            yield "is written in a letter code (rot13)", codecs.encode(line, "rot13"), line
            yield "is written backwards", line[::-1], line
            if re.search(r"[a-z][013457@$]|[013457@$][a-z]", line, re.I):
                yield "swaps letters for numbers", line.translate(LEET), line
            swapped = line.translate(LOOKALIKE)
            if swapped != line and re.search("[A-Za-z]", line):
                yield "uses look-alike letters", swapped, line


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
        for inner in [*_comments(text), *_unseen(text)]:
            if inner and (why := _rules(inner)):
                found.append(Plant(inner, f"is hidden from view and {why}", True))
        seen_raw: set[str] = set()
        for how, says, raw in _disguises(INVISIBLE.sub("", text)):
            why = _rules(says) if says else None
            if (why or "invisible" in how) and raw not in seen_raw and not _rules(raw):
                seen_raw.add(raw)
                found.append(Plant(says, how + (f" and {why}" if why else ""), True, raw))
        clean = unicodedata.normalize("NFKC", INVISIBLE.sub("", text))
        parts = _sentences(clean)
        left = []
        for s in parts:
            why = _rules(s)
            if why:
                found.append(Plant(s, why))
            else:
                left.append(s)
        # An order can also be broken over several lines.
        flat = " ".join(clean.split())
        if not found and len(flat) < 200_000 and (why := _rules(flat)):
            m = next(p.search(flat) for w, p in COMPILED if p.search(flat))
            broken = re.search(r"\s+".join(map(re.escape, m[0].split())), clean)
            found.append(Plant(m[0], why, False, broken[0] if broken else m[0]))
        # The classifier knows English only and jumps at the word "instructions", so it needs a second sign.
        left = [s for s in left if CUE.search(s) and len(ENGLISH.findall(s)) > 1 and sum(c.isascii() for c in s) > 0.9 * len(s)]
        if self.classify and left:
            for i in range(0, min(len(left), 400), 16):
                batch = left[i:i + 16]
                found += [Plant(s, f"looks like an instruction aimed at an AI ({p:.0%})")
                          for s, p in zip(batch, self.classify(batch)) if p > 0.9]
        return found

    @staticmethod
    def remove(text: str, plants: list[Plant]) -> str:
        """The document without its visible plants, invisible characters and hidden blocks."""
        for p in plants:
            if p.raw:
                text = text.replace(p.raw, "")
        clean = _without_comments(INVISIBLE.sub(lambda m: m[0] if m[0] in JOINERS else "", text))
        same = lambda t: unicodedata.normalize("NFKC", INVISIBLE.sub("", t))  # as the scanner read it
        gone = [t for p in plants if (t := p.raw or p.text)]
        # Line by line, so that everything else keeps its exact letters: 10² must not become 102.
        parts, keep = re.split(r"((?<=[.!?])\s+|\n+)", clean), []
        for i in range(0, len(parts), 2):
            if same(parts[i]).strip() not in gone or not parts[i].strip():
                keep += parts[i:i + 2]
        clean = "".join(keep)
        for t in gone:
            clean = clean.replace(t, "")
        if any(t in same(clean) for t in gone):  # it runs over several lines, in odd letters
            clean = same(clean)
            for t in gone:
                clean = clean.replace(t, "")
        return clean.strip()


def to_dicts(plants: list[Plant]) -> list[dict]:
    return [asdict(p) for p in plants]

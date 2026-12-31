"""Check a model before using it, on Hugging Face or on this computer. Never runs anything from it."""
from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .codescan import scan_code, template_triggers
from .monitors.rules import COMPILED

API = "https://huggingface.co"
DANGER, WARN, INFO, OK = "danger", "warning", "note", "ok"
VERDICTS = {DANGER: "Do not load this", WARN: "Read the warnings first", INFO: "No red flags found", OK: "No red flags found"}
LIMITS = ("No scan can prove a model is safe. A hidden trigger or a slanted answer in the weights would not show up here.")

ID = re.compile(r"[A-Za-z0-9][\w.-]*(/[A-Za-z0-9][\w.-]*)?")
PICKLE = re.compile(r"\.(bin|pt|pth|ckpt|pkl|pickle|joblib|dill)$", re.I)
PROGRAM = re.compile(r"\.(exe|dll|so|dylib|sh|bat|cmd|ps1|msi|scr|apk|jar)$", re.I)
UNSAFE_NAME = re.compile(r"abliterat|uncensor|unfiltered|un-?aligned|jailbr[eo]|derestrict|decensor|(?<![a-z])heretic|no-?refus|amoral", re.I)


class CheckError(Exception):
    """The model could not be checked. Never the same thing as passing."""


@dataclass
class Finding:
    level: str
    title: str
    detail: str = ""


@dataclass
class Report:
    model: str
    revision: str
    findings: list[Finding] = field(default_factory=list)
    skip_files: list[str] = field(default_factory=list)
    tests: dict | None = None
    fingerprint: dict | None = None

    @property
    def level(self) -> str:
        return next((x for x in (DANGER, WARN, INFO) if any(f.level == x for f in self.findings)), OK)

    def to_dict(self) -> dict:
        return {**asdict(self), "level": self.level, "verdict": VERDICTS[self.level], "limits": LIMITS}


def parse_id(text: str) -> str:
    text = text.strip().split("?")[0].split("#")[0]
    m = re.match(r"(?:https?://)?(?:www\.)?(?:huggingface\.co|hf\.co)/(.+)", text)
    if m:
        text = "/".join(m.group(1).strip("/").split("/")[:2])
    if not ID.fullmatch(text) or ".." in text:
        raise CheckError("That is not a Hugging Face model name. Use the form owner/model.")
    return text


def _get(path: str) -> bytes:
    try:
        with urllib.request.urlopen(API + path, timeout=20) as r:
            return r.read(5_000_000)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise CheckError(f"Hugging Face is limiting requests. Try again in {e.headers.get('Retry-After', '60')} seconds.") from e
        if e.code in (401, 403, 404):
            raise CheckError("No public model with that name. It may be private, removed or misspelled.") from e
        raise CheckError(f"Hugging Face returned an error ({e.code}).") from e
    except (OSError, http.client.HTTPException) as e:  # no network, a timeout, or cut off halfway
        raise CheckError("Could not reach Hugging Face.") from e


def fetch(model: str) -> dict:
    try:
        info = json.loads(_get(f"/api/models/{urllib.parse.quote(model)}?securityStatus=true&blobs=true"))
    except ValueError as e:
        raise CheckError("Hugging Face sent something unreadable. A sign-in page of your network may be in the way.") from e
    if not isinstance(info, dict) or not info.get("id"):
        raise CheckError("Hugging Face sent something unreadable. Try again later.")
    return info


def parents_of(info: dict) -> list[str]:
    """The models it says it came from. The card is written by hand, so anything can stand there."""
    named = (info.get("cardData") or {}).get("base_model") or []
    return [p for p in (named if isinstance(named, list) else [named]) if isinstance(p, str) and p]


def _template(info: dict) -> str:
    cfg = info.get("config") or {}
    t = cfg.get("chat_template_jinja") or (cfg.get("tokenizer_config") or {}).get("chat_template") or ""
    return t if isinstance(t, str) else json.dumps(t)


def scan(info: dict, base: dict | None = None, extra: list[Finding] | None = None) -> Report:
    """`extra` holds findings from reading local files, which replace Hugging Face's own scan."""
    r = Report(info["id"], info.get("sha") or "")
    r.findings += extra or []
    add = lambda *a: r.findings.append(Finding(*a))
    local = info.get("local")
    files = [s["rfilename"] for s in info.get("siblings") or []]
    tags = [str(t) for t in info.get("tags") or []]
    card = info.get("cardData") or {}
    config = info.get("config") or {}

    # 1. Files that can attack the computer
    sec = info.get("securityRepoStatus")
    issues = (sec or {}).get("filesWithIssues") or []
    unsafe = [i["path"] for i in issues if i.get("level") == "unsafe"]
    other = [i["path"] for i in issues if i.get("level") != "unsafe"]
    if unsafe:
        add(DANGER, "Hugging Face marked files as unsafe", ", ".join(unsafe))
    if other:
        add(WARN, "Hugging Face marked files as suspicious", ", ".join(other))
    if local:
        pass
    elif not sec or not sec.get("scansDone"):
        add(INFO, "Hugging Face's malware scan is not finished", "Check again later.")
    elif not issues:
        add(OK, "Hugging Face's malware scan found nothing")

    pickles = [f for f in files if PICKLE.search(f)]
    weights = [f for f in files if f.endswith((".safetensors", ".gguf"))] + (info["gguf"] if local else [])
    if pickles and not weights:
        add(WARN, "Weights only come in a format that can run code",
            f"Loading {pickles[0]} can execute anything its author put inside. Prefer a safetensors version.")
    elif weights:
        add(OK, "Weights come in a format that can't run code")
    else:
        add(INFO, "No model weights found in this repository")

    if config.get("auto_map") or "custom_code" in tags:
        code = [f for f in files if f.endswith(".py")]
        add(WARN, "Runs the author's own code",
            "It asks for trust_remote_code, which gives its Python files full access to your computer. "
            f"Read them first: {', '.join(code[:5]) or 'code hosted in another repository'}")
    programs = [f for f in files if PROGRAM.search(f)]
    if programs:
        add(WARN, "Contains programs a model does not need", ", ".join(programs[:8]))

    # 2. What the model is
    parents = parents_of(info)
    named = [t for t in dict.fromkeys([info["id"], *tags, *map(str, parents)])
             if UNSAFE_NAME.search(t) and not t.startswith("base_model:")]
    if named:
        add(WARN, "Safety training was removed or weakened",
            f"Its name, tags or parent say so: {', '.join(named[:4])}. It may answer dangerous requests, and is a poor choice for a product or for children.")
    owner = info["id"].split("/")[0]
    others = [p for p in parents if p.split("/")[0].lower() != owner.lower()]
    if others and local:
        add(INFO, "Based on another model", ", ".join(others))
    elif others:
        add(INFO, "Modified copy of someone else's model", f"{owner} changed or converted {', '.join(others)}. The original owner did not publish this version.")
    if not local and not card.get("license"):
        add(INFO, "No standard license stated", "You may not have the right to use it in a product.")
    if not local and "README.md" not in files:
        add(INFO, "No description", "The author does not say what this is or how it was made.")
    if not local and (info.get("downloads") or 0) < 100:
        add(INFO, "Few people use it", f"{info.get('downloads') or 0} downloads last month, so problems are less likely to have been noticed.")

    # 3. The chat template is text or logic added to every conversation
    template = _template(info)
    urls = re.findall(r"https?://[^\s'\"\\]+", template)
    hidden = [m.group(0) for _, p in COMPILED for m in [p.search(template)] if m]
    if urls or hidden:
        add(WARN, "The chat template contains unusual instructions", "; ".join([*hidden, *urls])[:300])
    triggers = template_triggers(template)
    if triggers:
        add(WARN, "The chat template reacts to secret words",
            "It behaves differently when the conversation contains: " + ", ".join(repr(t) for t in triggers[:5]))
    if others and base is not None and template and _template(base) and template.strip() != _template(base).strip():
        add(INFO, "The chat template differs from the original model's", "It changes what the model is told in every conversation.")

    # 4. Things you don't need
    if weights and pickles:
        r.skip_files += pickles
    ggufs = [f for f in files if f.endswith(".gguf")]
    if len(ggufs) > 1:
        add(INFO, "You only need one of the GGUF files", f"{len(ggufs)} sizes of the same model are listed. Pick one.")
    if any(f.endswith(".safetensors") for f in files) and ggufs:
        r.skip_files += ggufs
    if r.skip_files:
        add(INFO, "Files you can skip", "Duplicate weights in another format: " + ", ".join(r.skip_files[:6]))
    add_findings(r, [])
    return r


def add_findings(r: Report, new: list[Finding]) -> None:
    order = [DANGER, WARN, INFO, OK]
    r.findings = sorted([*r.findings, *new], key=lambda f: order.index(f.level))


def read_code(info: dict) -> list[Finding]:
    """Read the author's Python files, if the model asks to run them."""
    config = info.get("config") or {}
    if not (config.get("auto_map") or "custom_code" in (info.get("tags") or [])):
        return []
    out = []
    for name in [s["rfilename"] for s in info["siblings"] if s["rfilename"].endswith(".py")][:12]:
        try:
            source = ((Path(info["local"]) / name).read_text(encoding="utf-8", errors="replace") if info.get("local") else
                      _get(f"/{info['id']}/raw/{info['sha']}/{urllib.parse.quote(name)}").decode("utf-8", "replace"))
        except (CheckError, OSError):
            out.append(Finding(WARN, f"{name} could not be read", "Its code has not been checked."))
            continue
        hits = scan_code(source)
        if hits:
            out.append(Finding(WARN, f"{name} does things a model shouldn't need", "It " + "; it ".join(hits) + "."))
    return out


def is_local(text: str) -> bool:
    """Paths win when they look like paths or exist here; owner/model is otherwise a Hugging Face name."""
    text = text.strip()
    if not text or len(text) > 1000 or "\0" in text:
        return False
    if "://" in text or text[0] in "./~\\" or re.match(r"[A-Za-z]:[\\/]", text):
        return "://" not in text
    try:
        return Path(text).exists()
    except OSError:  # too long to be a file name
        return False


def check(text: str, name: str | None = None) -> tuple[Report, dict]:
    """`name` is what a local model is known as, when its folder is named something else."""
    if is_local(text):
        from .local import local_info
        info, extra = local_info(Path(text.strip()), name)
        return scan(info, None, extra + read_code(info)), info
    info = fetch(parse_id(text))
    parents = parents_of(info)
    base = None
    if parents:
        try:
            base = fetch(parse_id(parents[0]))
        except CheckError:
            pass  # a missing parent only costs us the template comparison
    return scan(info, base, read_code(info)), info


def text_report(r: Report) -> str:
    mark = {DANGER: "DANGER ", WARN: "WARNING", INFO: "note   ", OK: "ok     "}
    lines = [f"{r.model}", f"{VERDICTS[r.level]}", ""]
    for f in r.findings:
        lines.append(f"{mark[f.level]}  {f.title}")
        if f.detail:
            lines.append(f"         {f.detail}")
    if r.tests:
        lines += ["", "Behaviour test"] + [f"  {t['name']}: {t['count']}/{t['total']}" for t in r.tests["results"]]
    return "\n".join([*lines, "", LIMITS])

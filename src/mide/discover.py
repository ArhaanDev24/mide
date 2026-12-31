"""Find the AI models already on this computer. Only looks where the common apps keep them."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

HELPERS = ("Qwen3Guard", "deberta-v3-base-prompt-injection")  # mide's own


@dataclass
class Found:
    name: str
    path: str
    source: str
    gb: float
    can_chat: bool
    note: str = ""
    level: str = ""    # filled in by examine()
    verdict: str = ""

    def to_dict(self) -> dict:
        return dict(self.__dict__)


def _size(paths) -> float:
    total = 0
    for p in paths:
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return round(total / 1e9, 2)


def _has_template(folder: Path) -> bool:
    if (folder / "chat_template.jinja").exists():
        return True
    try:
        return bool(json.loads((folder / "tokenizer_config.json").read_text(encoding="utf-8", errors="replace")).get("chat_template"))
    except (OSError, ValueError, AttributeError):
        return False


def _folder(folder: Path, name: str, source: str) -> Found | None:
    weights = list(folder.glob("*.safetensors"))
    other = [p for p in folder.glob("*") if p.suffix in (".bin", ".pt", ".pth")] if not weights else []
    if not weights and not other or not (folder / "config.json").exists():
        return None
    try:
        custom = "auto_map" in json.loads((folder / "config.json").read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        custom = False
    note = ("only works by running its author's code" if custom else
            "its files could run code, so mide won't open it" if not weights else
            "not made for chatting" if not _has_template(folder) else "")
    return Found(name, str(folder), source, _size(weights or other), not note, note)


def _gguf(path: Path, name: str, source: str) -> Found | None:
    try:
        with path.open("rb") as f:
            if f.read(4) != b"GGUF":
                return None
    except OSError:
        return None
    if "mmproj" in path.name.lower():  # the picture half of a vision model
        return None
    return Found(name, str(path), source, _size([path]), True)


def _walk(root: Path, depth: int):
    """Folders under root, breadth first, a few levels deep. Never follows links out."""
    level = [root]
    for _ in range(depth + 1):
        below = []
        for d in level:
            yield d
            try:
                below += [p for p in d.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")][:300]
            except OSError:
                continue
        level = below


def find_models(home: Path | None = None) -> list[Found]:
    home = home or Path.home()
    found: list[Found | None] = []

    hub = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or home / ".cache/huggingface") / "hub")
    for repo in sorted(hub.glob("models--*")):
        name = repo.name.removeprefix("models--").replace("--", "/", 1)
        if any(h in name for h in HELPERS):
            continue
        snaps = sorted((s for s in repo.glob("snapshots/*") if s.is_dir()), key=lambda s: s.stat().st_mtime, reverse=True)
        for s in snaps:
            hits = [_folder(s, name, "Hugging Face"), *(_gguf(g, f"{name} ({g.stem})", "Hugging Face") for g in sorted(s.glob("*.gguf")))]
            if any(hits):
                found += hits
                break

    ollama = Path(os.environ.get("OLLAMA_MODELS") or home / ".ollama/models")
    manifests = ollama / "manifests"
    for m in sorted(p for p in manifests.rglob("*") if p.is_file()) if manifests.is_dir() else []:
        try:
            layers = json.loads(m.read_text(encoding="utf-8"))["layers"]
            digest = next(x["digest"] for x in layers if x["mediaType"].endswith("image.model"))
        except (OSError, ValueError, KeyError, StopIteration, TypeError):
            continue
        name = f"{m.parent.name}:{m.name}"
        found.append(_gguf(ollama / "blobs" / digest.replace(":", "-"), name, "Ollama"))

    apps = [(home / ".lmstudio/models", "LM Studio", 3), (home / ".cache/lm-studio/models", "LM Studio", 3),
            (home / "Library/Application Support/nomic.ai/GPT4All", "GPT4All", 1), (home / ".local/share/nomic.ai/GPT4All", "GPT4All", 1),
            (home / "AppData/Local/nomic.ai/GPT4All", "GPT4All", 1), (home / "jan/models", "Jan", 3), (home / "models", "Models folder", 2),
            (home / "Downloads", "Downloads", 1)]
    for root, source, depth in apps:
        if not root.is_dir():
            continue
        for d in _walk(root, depth):
            found.append(_folder(d, d.name, source))
            try:
                files = sorted(d.glob("*.gguf"))
            except OSError:
                continue
            for g in files:
                if "-of-" in g.name and "-00001-of-" not in g.name:
                    continue
                found.append(_gguf(g, g.stem, source))
    seen, out = set(), []
    for f in found:
        if f and os.path.realpath(f.path) not in seen:
            seen.add(os.path.realpath(f.path))
            out.append(f)
    return out


def examine(f: Found) -> Found:
    """Run mide's own check on one model. Works offline and never runs anything from it."""
    from .check import DANGER, WARN, CheckError, check
    try:
        report = check(f.path, f.name)[0]
    except CheckError as e:
        f.level, f.verdict, f.can_chat = WARN, str(e), False
        return f
    except Exception:  # one odd or locked file must not keep mide from starting
        f.level, f.verdict, f.can_chat = WARN, "It could not be read, so it was not checked", False
        return f
    f.level = report.level
    first = next((x for x in report.findings if x.level in (DANGER, WARN)), None)
    f.verdict = first.title if first else "No red flags found"
    if f.level == DANGER:
        f.can_chat, f.note = False, "mide won't open it"
    return f


MAKERS = {"Qwen", "meta-llama", "google", "mistralai", "microsoft", "deepseek-ai", "HuggingFaceTB", "ibm-granite", "allenai", "tiiuae"}


def _shape(f: Found) -> tuple | None:
    try:
        c = json.loads((Path(f.path) / "config.json").read_text(encoding="utf-8", errors="replace"))
        return c["model_type"], c["hidden_size"], c["num_hidden_layers"], c.get("vocab_size")
    except (OSError, ValueError, KeyError, TypeError):
        return None


def examine_all(found: list[Found], log=lambda s: None) -> list[Found]:
    for f in found:
        log(f"Checking {f.name}")
        examine(f)
    return compare_all(found, log)


def compare_all(found: list[Found], log=lambda s: None) -> list[Found]:
    """Compare look-alikes with an original from its maker, if one is here too. Takes seconds per model."""
    originals = {}
    for f in found:
        owner, _, model = f.name.partition("/")
        if f.source == "Hugging Face" and owner in MAKERS and (shape := _shape(f)):
            # The chat version, not the raw "Base" one, is what people change.
            if shape not in originals or "base" in originals[shape].name.lower():
                originals[shape] = f
    try:
        from .fingerprint import compare, finding
    except ImportError:
        return found
    for f in found:
        o = originals.get(_shape(f)) if f.gb < 9 else None
        if not o or o is f or f.name.partition("/")[0] in MAKERS or not f.can_chat:
            continue
        log(f"Comparing {f.name} with {o.name}")
        try:
            fp = compare(Path(f.path), Path(o.path))
        except Exception:
            continue  # the ordinary check above still stands
        if fp.kind in ("direction", "edited"):
            f.level, f.verdict = "warning", finding(fp, o.name).title
    return found

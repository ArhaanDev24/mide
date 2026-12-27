"""Check a model on this computer: a folder or a single weights file. Nothing in it is ever run."""
from __future__ import annotations

import io
import json
import pickletools
import re
import struct
import zipfile
from pathlib import Path

import yaml

from .check import DANGER, INFO, OK, PICKLE, WARN, CheckError, Finding

# What PyTorch and NumPy need to rebuild tensors. Anything else in a weights file is unexpected.
EXPECTED = re.compile(
    r"torch\._utils _rebuild_\w+|torch (\w+Storage|Size|device|bfloat16|float16|float32|float64|int8|int32|int64|uint8|bool)|"
    r"torch\.nn\.parameter Parameter|torch\.storage (\w+Storage|_load_from_bytes)|collections (OrderedDict|defaultdict)|"
    r"numpy(\._?core)?(\.multiarray)? (_reconstruct|scalar|ndarray|dtype)|_codecs encode")
HOSTILE = re.compile(
    r"^(os|posix|nt|subprocess|sys|shutil|socket|runpy|importlib|ctypes|pty|webbrowser|requests|urllib|http|"
    r"code|pip|asyncio|multiprocessing|threading|pickle|marshal|types|base64)\b|"
    r"^(builtins|__builtin__) (eval|exec|compile|open|getattr|__import__|breakpoint)")
STRINGS = {"SHORT_BINUNICODE", "BINUNICODE", "BINUNICODE8", "UNICODE", "SHORT_BINSTRING", "BINSTRING", "STRING"}
QUIET = {"MEMOIZE", "PUT", "BINPUT", "LONG_BINPUT", "FRAME"}


def pickle_imports(data) -> set[str]:
    """Every "module name" a pickle would import, read from its opcodes without unpickling it."""
    found, memo, recent = set(), {}, []  # recent: what the last value-pushing opcodes pushed
    for op, arg, _ in pickletools.genops(data):
        n = op.name
        if n in STRINGS:
            recent.append(arg if isinstance(arg, str) else arg.decode("latin1"))
        elif n in ("GET", "BINGET", "LONG_BINGET"):
            recent.append(memo.get(int(arg)))
        elif n == "MEMOIZE":
            memo[len(memo)] = recent[-1] if recent else None
        elif n in ("PUT", "BINPUT", "LONG_BINPUT"):
            memo[int(arg)] = recent[-1] if recent else None
        elif n in ("GLOBAL", "INST"):
            found.add(str(arg))
            recent.append(None)
        elif n == "STACK_GLOBAL":
            # Only trust the names if the two values just before are plain strings.
            pair = recent[-2:]
            found.add(" ".join(pair) if len(pair) == 2 and all(pair) else "unknown (hidden name)")
            recent.append(None)
        elif n.startswith("EXT"):
            found.add("unknown (extension code)")
            recent.append(None)
        elif n not in QUIET:
            recent.append(None)
        del recent[:-4]
    return found


def scan_pickle(path: Path) -> tuple[str, str]:
    """Returns (level, detail) for one pickle-based file."""
    names: set[str] = set()
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                inner = [i for i in z.infolist() if i.filename.endswith((".pkl", ".pickle"))]
                if not inner:
                    return WARN, "unusual layout, contents could not be checked"
                for i in inner:
                    if i.file_size > 300_000_000:
                        return WARN, "too large to check"
                    names |= pickle_imports(io.BytesIO(z.read(i)))
        else:
            with path.open("rb") as f:
                if f.read(1) != b"\x80":
                    return WARN, "not a format this can read, so its contents were not checked"
                f.seek(0)
                names |= pickle_imports(f)
                for _ in range(4):  # older PyTorch files hold several pickles, then raw tensor data
                    if f.read(1) != b"\x80":
                        break
                    f.seek(-1, 1)
                    names |= pickle_imports(f)
    except Exception as e:  # a file that breaks the reader has not been checked
        return WARN, f"could not be read ({type(e).__name__}), so its contents were not checked"
    hostile = sorted(n for n in names if HOSTILE.search(n))
    if hostile:
        return DANGER, "would run: " + ", ".join(n.replace(" ", ".") for n in hostile[:6])
    odd = sorted(n for n in names if not EXPECTED.fullmatch(n))
    if odd:
        return WARN, "imports things weights don't need: " + ", ".join(n.replace(" ", ".") for n in odd[:6])
    return OK, "only imports what is needed to load tensors"


def safetensors_ok(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            return n < 100_000_000 and isinstance(json.loads(f.read(n)), dict)
    except (ValueError, struct.error, OSError):
        return False


def gguf_metadata(path: Path) -> dict:
    """Text and number fields from a GGUF header. Long arrays (the vocabulary) are skipped."""
    sizes = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
    with path.open("rb") as f:
        def num(c):
            return struct.unpack("<" + c, f.read(struct.calcsize(c)))[0]

        def text():
            n = num("Q")
            if n > 10_000_000:
                raise ValueError("string too long")
            return f.read(n).decode("utf-8", "replace")

        def value(t):
            if t == 8:
                return text()
            if t == 9:
                kind, n = num("I"), num("Q")
                if n > 5_000_000:
                    raise ValueError("array too long")
                items = [value(kind) for _ in range(n)]
                return items if n < 100 else None
            return num(sizes[t])
        if f.read(4) != b"GGUF" or num("I") < 2:
            raise ValueError("not a GGUF file")
        num("Q")
        count = num("Q")
        if count > 10_000:
            raise ValueError("too many fields")
        return {text(): value(num("I")) for _ in range(count)}


def _json(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(errors="replace"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def local_info(path: Path) -> tuple[dict, list[Finding]]:
    """The same shape Hugging Face's API returns, built from files on disk, plus our own file scan."""
    path = path.expanduser().resolve()
    if path.is_file():
        root, paths = path.parent, [path]
    elif path.is_dir():
        root = path
        paths = [p for p in path.rglob("*") if p.is_file() and ".git" not in p.relative_to(path).parts]
    else:
        raise CheckError(f"Nothing found at {path}.")
    if len(paths) > 5000:
        raise CheckError("That folder has more than 5,000 files. Point to the model's own folder.")
    if not any(p.suffix.lower() in (".safetensors", ".gguf") or PICKLE.search(p.name) for p in paths):
        raise CheckError("No model weights there. Point to a folder or file with safetensors, GGUF or PyTorch weights.")

    findings: list[Finding] = []
    for p in paths:
        name = str(p.relative_to(root))
        if PICKLE.search(p.name):
            level, detail = scan_pickle(p)
            title = {DANGER: f"{name} would run code when opened", WARN: f"{name} may not be safe to open",
                     OK: f"{name} was read and looks normal"}[level]
            findings.append(Finding(level, title, detail[0].upper() + detail[1:] + "."))
        elif p.suffix == ".safetensors" and not safetensors_ok(p):
            findings.append(Finding(WARN, f"{name} is not a valid safetensors file", "It may be damaged or something else renamed."))

    inside = {str(p.relative_to(root)): p for p in paths}
    config = _json(inside["config.json"]) if "config.json" in inside else {}
    config["tokenizer_config"] = _json(inside["tokenizer_config.json"]) if "tokenizer_config.json" in inside else {}
    if "chat_template.jinja" in inside:
        config["chat_template_jinja"] = inside["chat_template.jinja"].read_text(errors="replace")
    card, tags = {}, []
    if "README.md" in inside:
        m = re.match(r"---\s*\n(.*?)\n---", inside["README.md"].read_text(errors="replace"), re.S)
        try:
            card = (yaml.safe_load(m.group(1)) if m else {}) or {}
        except yaml.YAMLError:
            card = {}
        card = card if isinstance(card, dict) else {}
        tags = card.get("tags") if isinstance(card.get("tags"), list) else []
    for p in paths:
        if p.suffix.lower() == ".gguf":
            try:
                meta = gguf_metadata(p)
            except (ValueError, KeyError, struct.error, RecursionError):
                findings.append(Finding(WARN, f"{p.name} is not a readable GGUF file", "It may be damaged or something else renamed."))
                continue
            tags = tags + [str(v) for k, v in meta.items() if v and re.match(r"general\.(name|finetune|basename|base_model\.\d+\.(name|repo_url))$", k)]
            tags += [str(t) for t in meta.get("general.tags") or []]
            if not config.get("chat_template_jinja") and meta.get("tokenizer.chat_template"):
                config["chat_template_jinja"] = meta["tokenizer.chat_template"]
    info = {"id": path.name, "sha": "", "local": str(path), "tags": tags, "cardData": card, "config": config,
            "siblings": [{"rfilename": n, "size": p.stat().st_size} for n, p in inside.items()]}
    return info, findings

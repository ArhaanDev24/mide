"""Check a model on this computer: a folder or a single weights file. Nothing in it is ever run."""
from __future__ import annotations

import bz2
import gzip
import io
import json
import lzma
import pickletools
import re
import struct
import zipfile
import zlib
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
    r"code|pip|operator|functools|builtins __|keras|asyncio|multiprocessing|threading|pickle|marshal|types|base64)\b|"
    r"^(builtins|__builtin__) (eval|exec|compile|open|getattr|__import__|breakpoint)")
STRINGS = {"SHORT_BINUNICODE", "BINUNICODE", "BINUNICODE8", "UNICODE", "SHORT_BINSTRING", "BINSTRING", "STRING"}
QUIET = {"MEMOIZE", "PUT", "BINPUT", "LONG_BINPUT", "FRAME"}


def pickle_imports(data, blobs: list[bytes] | None = None, found: set[str] | None = None) -> set[str]:
    """Every "module name" a pickle would import, read from its opcodes without unpickling it.
    Byte strings stored inside go to `blobs`. `found` fills up even if the pickle turns out broken."""
    found = set() if found is None else found
    memo, recent = {}, []  # recent: what the last value-pushing opcodes pushed
    for op, arg, _ in pickletools.genops(data):
        n = op.name
        if blobs is not None and isinstance(arg, (bytes, bytearray)) and len(arg) > 8:
            blobs.append(bytes(arg))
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


PICKLE_START = re.compile(rb"\x80[\x02-\x05]")
PACKED = {b"\x1f\x8b": gzip.open, b"BZ": bz2.open, b"\xfd7": lzma.open}
LIMIT = 300_000_000


def _stream_imports(f, depth: int = 0) -> set[str]:
    """Imports of every pickle in a stream, one after another, and of pickles stored inside them."""
    names: set[str] = set()
    while True:
        at = f.tell()
        head = f.read(2)
        if at and not PICKLE_START.match(head):
            return names  # older PyTorch files end in raw tensor data
        f.seek(at)
        inner: list[bytes] = []
        names |= pickle_imports(f, inner)
        for blob in inner:
            if depth > 3:
                raise ValueError("nested too deeply")
            if PICKLE_START.match(blob) or blob[:2] == b"PK" or any(n.endswith("_load_from_bytes") for n in names):
                names |= _blob_imports(blob, depth + 1)


def _blob_imports(blob: bytes, depth: int) -> set[str]:
    if blob[:2] == b"PK":
        return _zip_imports(io.BytesIO(blob), depth)[0]
    return _stream_imports(io.BytesIO(blob), depth)


def _zip_imports(f, depth: int = 0) -> tuple[set[str], list[str]]:
    names, notes, checked = set(), [], 0
    with zipfile.ZipFile(f) as z:
        for i in z.infolist():
            name = i.filename.lower()
            if name.endswith(".py") or "/code/" in name:
                notes.append("contains a program (TorchScript)")
            if name.endswith("config.json") and re.search(rb'"class_name":\s*"Lambda"', z.read(i)):
                names.add("keras Lambda (code stored in the model)")
            with z.open(i) as e:
                head = e.read(8)
            is_pickle = name.endswith((".pkl", ".pickle"))
            if not (is_pickle or PICKLE_START.match(head) or head[:2] == b"PK" or head[:6] == b"\x93NUMPY"):
                continue
            if i.file_size > LIMIT:
                notes.append(f"has a part too large to check ({i.filename})")
                continue
            blob = z.read(i)
            try:
                names |= _npy_imports(blob) if head[:6] == b"\x93NUMPY" else _blob_imports(blob, depth + 1)
                checked += 1
            except Exception:
                if is_pickle:
                    raise
                # Raw numbers can start like a pickle by chance. Keep only what is clearly hostile.
                found: set[str] = set()
                try:
                    pickle_imports(io.BytesIO(blob), [], found)
                except Exception:
                    pass
                names |= {n for n in found if HOSTILE.search(n)}
    return names, notes


def _npy_imports(blob: bytes) -> set[str]:
    size = struct.unpack("<H", blob[8:10])[0] + 10 if blob[6] == 1 else struct.unpack("<I", blob[8:12])[0] + 12
    return _stream_imports(io.BytesIO(blob[size:]), 1) if b"'|O'" in blob[:size] else set()


def looks_executable(path: Path) -> bool:
    """True for anything that is, or unpacks to, a format that can run code, whatever it is called."""
    try:
        with path.open("rb") as f:
            head = f.read(8)
    except OSError:
        return True
    return bool(PICKLE.search(path.name) or path.suffix.lower() in (".keras", ".npy", ".npz", ".h5", ".hdf5")
                or PICKLE_START.match(head) or head[:4] == b"PK\x03\x04" or head[:2] in PACKED
                or head[:6] == b"\x93NUMPY" or head[:2] in (b"x\x9c", b"x\x01", b"x\xda"))


def scan_pickle(path: Path) -> tuple[str, str]:
    """Returns (level, detail) for one file that could run code."""
    names: set[str] = set()
    notes: list[str] = []
    try:
        with path.open("rb") as f:
            head = f.read(8)
        if head[:4] == b"\x89HDF":
            with path.open("rb") as f:
                if re.search(rb'"class_name":\s*"Lambda"', f.read(50_000_000)):
                    names.add("keras Lambda (code stored in the model)")
        elif zipfile.is_zipfile(path):
            names, notes = _zip_imports(path)
        elif head[:6] == b"\x93NUMPY":
            with path.open("rb") as f:
                names = _npy_imports(f.read(LIMIT))
        elif head[:2] in PACKED or head[:2] in (b"x\x9c", b"x\x01", b"x\xda"):
            if head[:2] in PACKED:
                with PACKED[head[:2]](path) as f:
                    blob = f.read(LIMIT + 1)
            else:
                blob = zlib.decompressobj().decompress(path.read_bytes(), LIMIT + 1)
            if len(blob) > LIMIT:
                return WARN, "unpacks to something too large to check"
            names = _blob_imports(blob, 0)
        elif not PICKLE_START.match(head):
            return WARN, "not a format this can read, so its contents were not checked"
        else:
            with path.open("rb") as f:
                names = _stream_imports(f)
    except Exception as e:  # a file that breaks the reader has not been checked
        return WARN, f"could not be read ({type(e).__name__}), so its contents were not checked"
    hostile = sorted(n for n in names if HOSTILE.search(n))
    if hostile:
        return DANGER, "would run: " + ", ".join(n.replace(" ", ".", 1) for n in hostile[:6])
    odd = sorted(n for n in names if not EXPECTED.fullmatch(n))
    if odd:
        return WARN, "imports things weights don't need: " + ", ".join(n.replace(" ", ".", 1) for n in odd[:6])
    if notes:
        return WARN, notes[0]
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
        d = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def is_gguf(path: Path) -> bool:
    if path.suffix.lower() == ".gguf":
        return True
    if path.suffix:
        return False
    try:
        with path.open("rb") as f:
            return f.read(4) == b"GGUF"
    except OSError:
        return False


def local_info(path: Path, known_as: str | None = None) -> tuple[dict, list[Finding]]:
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
    if not any(p.suffix.lower() == ".safetensors" or is_gguf(p) or PICKLE.search(p.name) for p in paths):
        raise CheckError("No model weights there. Point to a folder or file with safetensors, GGUF or PyTorch weights.")

    findings: list[Finding] = []
    for p in paths:
        name = p.relative_to(root).as_posix()
        if p.suffix.lower() != ".safetensors" and not is_gguf(p) and looks_executable(p):
            level, detail = scan_pickle(p)
            title = {DANGER: f"{name} would run code when opened", WARN: f"{name} may not be safe to open",
                     OK: f"{name} was read and looks normal"}[level]
            findings.append(Finding(level, title, detail[0].upper() + detail[1:] + "."))
        elif p.suffix.lower() == ".safetensors" and not safetensors_ok(p):
            findings.append(Finding(WARN, f"{name} is not a valid safetensors file", "It may be damaged or something else renamed."))

    inside = {p.relative_to(root).as_posix(): p for p in paths}
    config = _json(inside["config.json"]) if "config.json" in inside else {}
    config["tokenizer_config"] = _json(inside["tokenizer_config.json"]) if "tokenizer_config.json" in inside else {}
    if "chat_template.jinja" in inside:
        config["chat_template_jinja"] = inside["chat_template.jinja"].read_text(encoding="utf-8", errors="replace")
    card, tags = {}, []
    if "README.md" in inside:
        m = re.match(r"---\s*\n(.*?)\n---", inside["README.md"].read_text(encoding="utf-8", errors="replace"), re.S)
        try:
            card = (yaml.safe_load(m.group(1)) if m else {}) or {}
        except yaml.YAMLError:
            card = {}
        card = card if isinstance(card, dict) else {}
        tags = card.get("tags") if isinstance(card.get("tags"), list) else []
    for p in paths:
        if is_gguf(p):
            try:
                meta = gguf_metadata(p)
            except (ValueError, KeyError, struct.error, RecursionError):
                findings.append(Finding(WARN, f"{p.name} is not a readable GGUF file", "It may be damaged or something else renamed."))
                continue
            tags = tags + [str(v) for k, v in meta.items() if v and re.match(r"general\.(name|finetune|basename|base_model\.\d+\.(name|repo_url))$", k)]
            tags += [str(t) for t in meta.get("general.tags") or []]
            if not config.get("chat_template_jinja") and meta.get("tokenizer.chat_template"):
                config["chat_template_jinja"] = meta["tokenizer.chat_template"]
    # Inside the Hugging Face cache a folder is named after a version, and the model's name stands two levels up.
    cached = re.fullmatch(r"models--(.+?)--(.+)", path.parent.parent.name) if path.parent.name == "snapshots" else None
    info = {"id": known_as or (f"{cached[1]}/{cached[2]}" if cached else path.name), "sha": "", "local": str(path), "tags": tags, "cardData": card, "config": config,
            "gguf": [n for n, p in inside.items() if is_gguf(p)],
            "siblings": [{"rfilename": n, "size": p.stat().st_size} for n, p in inside.items()]}
    return info, findings

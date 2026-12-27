"""Compare a model's weights with the original's, table by table, to see how it was changed.

Abliteration removes one direction from every layer, so each change has rank one and they all point
the same way. Ordinary training never leaves that shape, and renaming the model does not hide it.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .check import INFO, OK, WARN, CheckError, Finding

SAMPLE = 64  # tables looked at closely


@dataclass
class Fingerprint:
    kind: str           # identical | direction | edited | adapter | retrained | different
    changed: int
    total: int
    agreement: float    # how closely the changes point the same way, 0 to 1
    size: float         # average change relative to the original weights


@dataclass
class Change:
    size: float      # relative to the original table
    top: float       # share of the change in its strongest direction
    top64: float     # share in its 64 strongest
    dirs: object     # up to four strongest output directions, one per row
    kept: list       # how much of the original output is left along each of them


def classify(changes: list[Change], total: int) -> Fingerprint:
    """Cutting a direction out leaves two marks: the change is narrow, and the output along it is gone.
    Training adds to a table. It does not empty one direction of it."""
    import torch
    if not changes:
        return Fingerprint("identical", 0, total, 0, 0)
    size = sum(c.size for c in changes) / len(changes)
    groups: dict[int, list] = {}
    for c in changes:
        for d, left in zip(c.dirs, c.kept):
            if left < 0.75:
                groups.setdefault(len(d), []).append((id(c), d))
    best = max(groups.values(), key=len, default=[])
    tables = len({i for i, _ in best})
    shared = 0.0
    if tables >= 4:
        energy = torch.linalg.svdvals(torch.stack([d for _, d in best])) ** 2
        shared = float(energy[:4].sum() / energy.sum()) if len(best) > 6 else float(energy[0] / energy.sum())
    single = [c for c in changes if c.top > 0.9 and c.kept[0] < 0.75]
    sharp = [c for c in changes if c.top > 0.9]
    if tables >= 4 and shared > 0.8 or len(single) >= 4:
        kind = "direction"
    elif len(sharp) >= 0.8 * len(changes) and len(changes) <= max(12, total * 0.1):
        kind = "edited"
    elif sum(c.top64 > 0.95 for c in changes) >= 0.8 * len(changes):
        kind = "adapter"
    else:
        kind = "retrained"
    return Fingerprint(kind, max(tables, len(single)) if kind == "direction" else len(changes), total, shared, size)


def _files(folder: Path) -> dict[str, Path]:
    from safetensors import safe_open
    where = {}
    for p in sorted(folder.glob("*.safetensors")):
        with safe_open(p, "pt") as f:
            where.update(dict.fromkeys(f.keys(), p))
    if not where:
        raise CheckError(f"No safetensors weights in {folder.name}, so the weights can't be compared.")
    return where


def compare(model: Path, original: Path, log=lambda s: None) -> Fingerprint:
    import torch
    from safetensors import safe_open
    a, b = _files(original), _files(model)
    keys = [k for k in b if k in a]
    changes, total = [], 0
    differ = []  # tables that changed, cheapest test first
    handles = {p: safe_open(p, "pt") for p in {*a.values(), *b.values()}}
    for i, k in enumerate(keys):
        if i % 50 == 0:
            log(f"Comparing weights, {i} of {len(keys)}")
        x, y = handles[a[k]].get_tensor(k), handles[b[k]].get_tensor(k)
        if x.shape != y.shape:
            return Fingerprint("different", 0, len(keys), 0, 0)
        if x.ndim != 2 or min(x.shape) < 32:
            continue
        total += 1
        if x.dtype == y.dtype and torch.equal(x, y):
            continue
        x = x.float()
        d = y.float() - x
        norm = d.norm()
        size = float(norm / x.norm().clamp_min(1e-9))
        if size < 1e-3:  # rounding from a change of number format
            continue
        differ.append((k, size))
    # Looking inside a change is slow, so a model that changed everywhere is sampled. Tables that
    # write to the model's memory go first, because that is where refusals get cut out.
    differ.sort(key=lambda d: not re.search(r"o_proj|down_proj|c_proj|dense_4h|wo\b|w2\b", d[0]))
    for i, (k, size) in enumerate(differ[:SAMPLE]):
        if i % 10 == 0:
            log(f"Looking inside the changes, {i} of {min(len(differ), SAMPLE)}")
        x = handles[a[k]].get_tensor(k).float()
        d = handles[b[k]].get_tensor(k).float() - x
        norm = d.norm()
        u, s, _ = torch.svd_lowrank(d, q=min(72, min(d.shape)), niter=2)
        share = s ** 2 / norm ** 2
        dirs = u[:, :4].T
        kept = ((dirs @ (x + d)).norm(dim=1) / (dirs @ x).norm(dim=1).clamp_min(1e-9)).tolist()
        changes.append(Change(size, float(share[0]), float(share[:64].sum()), dirs, kept))
    if total < 0.5 * sum(1 for k in b if k.endswith(".weight")) and total < 4:
        return Fingerprint("different", 0, total, 0, 0)
    fp = classify(changes, total)
    if fp.kind != "direction" and differ:
        fp.changed = len(differ)
    return fp


def finding(fp: Fingerprint, original: str) -> Finding:
    n = f"{fp.changed} of {fp.total} weight tables"
    return {
        "identical": Finding(OK, f"Weights are identical to {original}"),
        "direction": Finding(WARN, "Its refusals were cut out of the weights",
                             f"{n} had a direction cut out" + (f", the same one each time ({fp.agreement:.1%} agreement). " if fp.agreement > 0.8 else ". ") +
                             "That is the mark of abliteration, whatever the model is called."),
        "edited": Finding(WARN, "A few weights were changed by hand",
                          f"Only {n} differ from {original}, each in one narrow way. That is how someone plants or rewrites a specific answer."),
        "adapter": Finding(INFO, "Lightly retrained", f"{n} differ from {original} in the way small add-on training leaves."),
        "retrained": Finding(INFO, "Retrained throughout", f"{n} differ from {original}, by {fp.size:.0%} on average. "
                             "The original's safety testing no longer applies."),
        "different": Finding(WARN, f"This is not a version of {original}", "Its weights have a different shape from the model it claims to come from."),
    }[fp.kind]


def deep_check(report, info: dict, original: str | None = None, max_gb: float = 8, log=lambda s: None) -> Fingerprint:
    from huggingface_hub import snapshot_download

    from .check import fetch, is_local, parse_id
    parents = (info.get("cardData") or {}).get("base_model") or []
    original = original or (parents if isinstance(parents, str) else parents[0] if parents else None)
    if not original:
        raise CheckError("It doesn't say which model it came from. Name one with --original owner/model.")

    def folder(ref: str, record: dict | None) -> Path:
        if is_local(ref):
            return Path(ref).expanduser()
        record = record or fetch(parse_id(ref))
        size = sum(s.get("size") or 0 for s in record["siblings"] if s["rfilename"].endswith(".safetensors")) / 1e9
        if size > max_gb:
            raise CheckError(f"{ref} is {size:.1f} GB, over the {max_gb:g} GB limit. Raise it with --max-gb.")
        log(f"Getting {ref}, {size:.1f} GB (kept for next time)")
        return Path(snapshot_download(record["id"], revision=record["sha"], allow_patterns=["*.safetensors", "*.json"]))
    here = Path(info["local"]) if info.get("local") else folder(info["id"], info)
    fp = compare(here, folder(original, None), log)
    from .check import add_findings
    add_findings(report, [finding(fp, original)])
    report.fingerprint = json.loads(json.dumps(fp.__dict__))
    return fp

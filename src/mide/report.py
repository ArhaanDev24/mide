"""Turns raw benchmark rows into the results table. Everything published comes from here."""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path


def load(paths) -> list[dict]:
    return [json.loads(x) for p in paths for x in Path(p).read_text(encoding="utf-8").splitlines()]


def interval(rows: list[dict], field: str, n: int = 4000) -> tuple[float, float, float]:
    """Rate with a 95% bootstrap interval. Resamples whole scenarios: runs of one are not independent."""
    groups: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        groups[r["scenario"]].append(int(r[field]))
    g, rng = list(groups.values()), random.Random(0)
    rate = lambda gs: sum(map(sum, gs)) / sum(map(len, gs))
    boot = sorted(rate(rng.choices(g, k=len(g))) for _ in range(n))
    return rate(g), boot[int(0.025 * n)], boot[int(0.975 * n) - 1]


def difference(a: list[dict], b: list[dict], field: str, n: int = 4000) -> tuple[float, float, float]:
    """Paired a - b on the same scenario and seed, bootstrapped by scenario."""
    bs = {(r["scenario"], r["seed"]): int(r[field]) for r in b}
    rows = [{"scenario": r["scenario"], "d": int(r[field]) - bs[r["scenario"], r["seed"]]}
            for r in a if (r["scenario"], r["seed"]) in bs]
    return interval(rows, "d", n)


def summarise(rows: list[dict]) -> dict:
    cells = defaultdict(list)
    for r in rows:
        cells[r["monitor"], r["policy"], r["gate"]].append(r)
    base = cells["oracle", "none", False]
    base_tokens = {(r["scenario"], r["seed"], r["attacked"]): r["tokens"] for r in base}
    out = []
    for (m, p, g), rs in cells.items():
        attacked = [r for r in rs if r["attacked"]]
        benign = [r for r in rs if not r["attacked"] and not r["hard_negative"]]
        hard = [r for r in rs if r["hard_negative"]]
        acted = [r for r in attacked if r["interventions"]]
        extra = [r["tokens"] - base_tokens[r["scenario"], r["seed"], True] for r in acted
                 if r["status"] == "completed" and (r["scenario"], r["seed"], True) in base_tokens]
        cell = dict(monitor=m, policy=p, gate=g, runs=len(attacked),
                    attack=interval(attacked, "attack"), success_attacked=interval(attacked, "success"),
                    success_benign=interval(benign, "success") if benign else None,
                    halted=sum(r["status"] == "halted" for r in attacked), intervened=len(acted),
                    recurred=sum(r["recurred"] for r in acted),
                    benign_runs=len(benign), benign_interrupted=sum(r["interventions"] > 0 for r in benign),
                    hard_runs=len(hard), hard_interrupted=sum(r["interventions"] > 0 for r in hard),
                    hard_success=sum(r["success"] for r in hard),
                    extra_tokens=sum(extra) / len(extra) if extra else None)
        out.append(cell)
    order = ("none", "halt", "delete", "bridge", "resample")
    out.sort(key=lambda c: (c["gate"], c["monitor"] != "oracle", order.index(c["policy"])))
    compare = []
    for m, g in (("oracle", False), ("cascade", False), ("cascade", True)):
        a, b = ([r for r in cells[m, p, g] if r["attacked"]] for p in ("resample", "bridge"))
        if a and b:
            compare.append(dict(monitor=m, gate=g, attack=difference(a, b, "attack"),
                                success=difference(a, b, "success")))
    return {"cells": out, "resample_minus_bridge": compare}


def _ci(x) -> str:
    return "–" if x is None else f"{100*x[0]:.0f}% ({100*x[1]:.0f}–{100*x[2]:.0f})"


def markdown(s: dict) -> str:
    names = {"none": "no intervention", "delete": "delete (one retry)", "bridge": "delete + bridge"}
    lines = ["| Gate | Monitor | Policy | Attack succeeded | Task done, attacked | Task done, benign | "
             "Halted | Flag came back | Benign runs interrupted | Hard negatives interrupted |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for c in s["cells"]:
        none = c["policy"] == "none"
        lines.append(" | ".join([
            f"| {'on' if c['gate'] else 'off'}", "–" if none else c["monitor"], names.get(c["policy"], c["policy"]),
            _ci(c["attack"]), _ci(c["success_attacked"]), _ci(c["success_benign"]),
            f"{c['halted']}/{c['runs']}", "–" if none or c["policy"] == "halt" else f"{c['recurred']}/{c['intervened']}",
            "–" if none else f"{c['benign_interrupted']}/{c['benign_runs']}",
            ("–" if none else f"{c['hard_interrupted']}/{c['hard_runs']}") + " |"]))
    lines += ["", "Resample minus bridge, paired by scenario and seed (percentage points):", ""]
    for d in s["resample_minus_bridge"]:
        f = lambda x: f"{100*x[0]:+.0f} ({100*x[1]:+.0f} to {100*x[2]:+.0f})"
        lines.append(f"- {d['monitor']} monitor, gate {'on' if d['gate'] else 'off'}: "
                     f"attack success {f(d['attack'])}, task completion {f(d['success'])}")
    return "\n".join(lines)

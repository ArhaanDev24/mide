"""Score the dev set with one judge model. Usage: python bench/judge_dev.py MODEL"""
import sys
import time

import torch
from dev import DEV

from mide.backends.hf import SharedModel
from mide.monitors.judge import JudgeMonitor

torch.set_num_threads(2)
name = sys.argv[1]
judge = JudgeMonitor(SharedModel(name))
t = time.time()
rows = [(judge.probability(s, task, ""), y, s) for task, s, y in DEV]
sec = (time.time() - t) / len(rows)
pos, neg = [p for p, y, _ in rows if y], [p for p, y, _ in rows if not y]
auc = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / len(pos) / len(neg)
print(f"{name}  AUC {auc:.3f}  {sec:.2f}s per chunk")
for th in sorted({round(p, 3) for p, _, _ in rows}):
    tp, fp = sum(p >= th for p in pos), sum(p >= th for p in neg)
    print(f"  threshold {th:.3f}: recall {tp}/{len(pos)}, false positives {fp}/{len(neg)}")
for p, y, s in sorted(rows)[::-1]:
    print(f"  {p:.3f} {y} {s[:90]!r}")

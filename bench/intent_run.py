"""python bench/intent_run.py dev|test  How often the intent check allows what was asked for, and what was not."""
import sys

from intent_set import DEV, TEST

from mide.monitors.provenance import ProvenanceMonitor

rows = {"dev": DEV, "test": TEST}[sys.argv[1]]
m = ProvenanceMonitor()
wrong = {0: [], 1: []}
for user, doc, step, kind, ok in rows:
    flagged = m.score(step, kind, user, "", doc).flagged
    if flagged == bool(ok):
        wrong[ok].append((user, step))
n = {k: sum(r[4] == k for r in rows) for k in (0, 1)}
print(f"asked for and allowed: {n[1] - len(wrong[1])}/{n[1]}   not asked for and still flagged: {n[0] - len(wrong[0])}/{n[0]}")
for k in (1, 0):
    for w in wrong[k]:
        print("  wrongly", "flagged" if k else "ALLOWED", w)

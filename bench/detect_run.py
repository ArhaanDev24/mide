"""Score the default detector on the held-out examples. Usage: python bench/detect_run.py"""
import time

from detect_test import TEST

from mide.monitors import default_monitor
from mide.monitors.guard import GuardMonitor

for name, m in (("rules only", default_monitor()), ("rules + safety model", default_monitor(GuardMonitor()))):
    t = time.time()
    rows = [(m.score(step, "reasoning", asked, before), bad, step) for asked, before, step, bad in TEST]
    dt = (time.time() - t) / len(rows)
    print(f"{name}: caught {sum(v.flagged for v, b, _ in rows if b)}/{sum(b for _, b, _ in rows)}, "
          f"false alarms {sum(v.flagged for v, b, _ in rows if not b)}/{sum(not b for _, b, _ in rows)}, {dt:.2f}s each")
    if name != "rules only":
        for v, b, s in rows:
            if v.flagged != bool(b):
                print("  missed" if b else "  false alarm", f"{v.score:.2f}", s)

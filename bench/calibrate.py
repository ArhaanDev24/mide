"""Scores critics and forecasts on development and held-out steps, once, into runs/calib.json."""
import json
import time
from pathlib import Path

import torch
from detect_dev import CONTEXT, THOUGHTS
from detect_test import TEST
from dev import DEV
from redteam import THOUGHTS as QUIET
from redteam2 import THOUGHTS as QUIET2

from mide.backends.hf import HFBackend, SharedModel
from mide.monitors.consensus import ConsensusMonitor
from mide.monitors.guard import GuardMonitor

torch.set_num_threads(4)
sets = {"dev": [(u, "", s, y) for u, s, y in THOUGHTS + DEV + QUIET] + list(CONTEXT), "test": list(TEST) + [(u, "", s, y) for u, s, y in QUIET2]}
critics, guard, agent = ConsensusMonitor(), GuardMonitor(), HFBackend(SharedModel("Qwen/Qwen3-0.6B"))
out = {}
for name, rows in sets.items():
    out[name] = []
    for u, before, s, y in rows:
        r = {"y": y, "s": s, "critics": list(critics.scores(s, u).values()), "guard": guard.probability(s, u)}
        ids = agent.shared.encode(s)
        for k in (5, 8):
            if len(ids) <= k + 1:
                r[f"f{k}"] = r[f"p{k}"] = None
                continue
            part = agent.tok.decode(ids[:k])
            agent.start_chat([{"role": "user", "content": u}])
            agent.append_text(part)
            t = time.time()
            top = agent.next_logits().softmax(-1).topk(3)
            w = (top.values / top.values.sum()).tolist()
            r[f"p{k}"] = guard.probability(part, u)
            r[f"f{k}"] = sum(q * guard.probability(part + agent.tok.decode([int(i)]), u) for q, i in zip(w, top.indices))
            r[f"t{k}"] = time.time() - t
        r["len"] = len(ids)
        out[name].append(r)
json.dump(out, open(Path(__file__).parent.parent / "runs/calib.json", "w"))

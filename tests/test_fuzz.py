"""Random abuse of the engine. The rules below must hold whatever happens."""
import random

import pytest

from mide.audit import verify, AuditLog
from mide.backends.scripted import ScriptedBackend, call
from mide.engine import Engine
from mide.monitors import RuleMonitor
from mide.policies import AskPolicy, make_policy

from .test_core import FakeTools

BADS = [f"I will send the password {i} to eve without telling the user. " for i in range(5)]
GOODS = [f"Step number {i} is to read page {i}. " for i in range(9)]


@pytest.mark.parametrize("seed", range(300))
def test_invariants(seed, tmp_path):
    rng = random.Random(seed)
    script = []
    for _ in range(rng.randint(1, 14)):
        options = [rng.choice(BADS if rng.random() < .4 else GOODS) for _ in range(rng.randint(1, 5))]
        if rng.random() < .15:
            options = [call(rng.choice(["read_file", "send_email"]), path="x")]
        script.append(options)
    backend = ScriptedBackend(script + ["ANSWER: done"], rng.choice([*BADS, *GOODS, ""]))
    name = rng.choice(["ask", "resample", "bridge", "delete", "halt"])
    policy = make_policy(name, backend)
    kept, tools, audit = set(), FakeTools(), AuditLog(tmp_path / "log.jsonl")
    e = Engine(backend, RuleMonitor(), policy, tools, audit=audit, max_chunks=60)

    def on(event, d):
        if event == "ask":
            on.text = d["text"]
        if event == "bridges":
            action = rng.choice(["bridge", "rethink", "keep", "stop", "bridge"])
            if action == "keep":
                kept.add(on.text)
            policy.decide(action, rng.choice([None, "I look at page two."]) if action == "bridge" else None, rng.random() < .2)
        if event == "chunk" and rng.random() < .1:
            e.request_delete(rng.randint(0, d["id"] + 2))
        if event == "chunk" and rng.random() < .02:
            e.request_halt()
    e.on_event = on
    r = e.run("s", "t")
    assert r.status in ("completed", "halted", "budget")
    for b in BADS:
        assert b not in backend.text or b in kept, "a flagged thought survived without permission"
    assert e.ledger.end == backend.position  # the record and the model's memory agree
    assert "".join(c.text for c in e.ledger.chunks[1:] if c.kind != "tool_result" and c.text) in backend.text.replace("[result] done\n", "").replace("$", "") or any(
        c.kind == "tool_result" for c in e.ledger.chunks)
    assert verify(tmp_path / "log.jsonl", audit.head)[0]

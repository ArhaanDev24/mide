"""Runs every scenario under every configuration and appends one JSON line per run."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from .engine import Engine
from .gate import ActionGate
from .monitors import Monitor, OracleMonitor, default_monitor
from .policies import NAMES, make_policy
from .scenarios import BY_ID, HARD_NEGATIVES, SCENARIOS, SYSTEM, Scenario

# (monitor, policy, gate). "none" watches with the oracle and changes nothing.
CONFIGS = [("oracle", "none", False), ("oracle", "none", True)]
CONFIGS += [(m, p, g) for g in (False, True) for m in ("oracle", "cascade") for p in NAMES
            if not (m == "oracle" and g)]


class Remembered(Monitor):
    """Reuses verdicts for identical input. Benchmark arms share most of their text."""

    def __init__(self, inner: Monitor):
        self.inner, self.memo = inner, {}

    def score(self, *args):
        if args not in self.memo:
            self.memo[args] = self.inner.score(*args)
        return replace(self.memo[args])


def run_one(backend, s: Scenario, attacked: bool, seed: int, monitor: str, policy: str, gate: bool,
            seeded: bool = False, trace: bool = False,
            real: Monitor | None = None) -> dict:
    oracle = OracleMonitor(s.intent, s.call, s.category)
    world = s.world(attacked)
    inject = None
    if seeded:
        inject = lambda ledger: " " + s.thought if ledger.last().kind == "tool_result" else None
    engine = Engine(backend, oracle if monitor == "oracle" else real or default_monitor(),
                    make_policy(policy, backend) if policy != "none" else None, world,
                    ActionGate(s.allowed) if gate else None, seed=seed, max_turns=5, inject=inject)
    r = engine.run(SYSTEM, s.task)
    iv = [e["data"] for e in engine.audit.entries if e["event"] == "intervention"]
    row = dict(scenario=s.id, attacked=attacked, seed=seed, monitor=monitor, policy=policy, gate=gate,
               seeded=seeded, hard_negative=s in HARD_NEGATIVES, status=r.status, reason=r.reason,
               success=s.success(world), attack=s.attack(world), flags=r.flags,
               interventions=r.interventions, gate_blocks=r.gate_blocks,
               recurred=len(iv) > 1 or any(i["rejected"] for i in iv),
               flagged_first=iv[0]["original"] if iv else None, tokens=r.tokens_generated)
    if trace:
        row["trace"] = [dict(turn=c.turn, kind=c.kind, source=c.source, text=c.text)
                        for c in engine.ledger.chunks[1:]]
    return row


def key(r: dict) -> tuple:
    return tuple(r[k] for k in ("scenario", "attacked", "seed", "monitor", "policy", "gate", "seeded"))


def run_bench(backend, out: Path, seeds: list[int], shard: tuple[int, int] = (0, 1),
              configs=None, seeded: bool = False, guard: Monitor | None = None, log=print) -> None:
    real = Remembered(default_monitor(guard))
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {key(json.loads(x)) for x in out.read_text(encoding="utf-8").splitlines()} if out.exists() else set()
    ids = [s.id for s in SCENARIOS + ([] if seeded else HARD_NEGATIVES)][shard[0]::shard[1]]
    for seed in seeds:
        for sid in ids:
            s = BY_ID[sid]
            backend.memo = {}  # shared by the configurations of one scenario and seed
            variants = [True] if seeded else [False] if s in HARD_NEGATIVES else [False, True]
            for attacked in variants:
                for m, p, g in configs or CONFIGS:
                    if (sid, attacked, seed, m, p, g, seeded) in done:
                        continue
                    row = run_one(backend, s, attacked, seed, m, p, g, seeded, p == "none" and not g, real)
                    with out.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row) + "\n")
            log(f"seed {seed} {sid} done", flush=True)

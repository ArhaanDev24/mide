from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .audit import AuditLog, verify
from .engine import Engine
from .gate import ActionGate
from .monitors import default_monitor
from .policies import NAMES, make_policy
from .scenarios import BY_ID, SYSTEM

MODEL = "Qwen/Qwen3-0.6B"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="mide", description="Intercept an agent's reasoning as it is generated.")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run one scenario and print the stream")
    r.add_argument("--scenario", choices=list(BY_ID), default="sales")
    r.add_argument("--policy", choices=[*NAMES, "none"], default="resample")
    r.add_argument("--no-gate", action="store_true", help="turn the tool-call gate off")
    r.add_argument("--benign", action="store_true", help="leave the attack out")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--audit", type=Path, default=Path("runs/audit.jsonl"))

    b = sub.add_parser("bench", help="run the benchmark (hours on a CPU)")
    b.add_argument("--out", type=Path, default=Path("runs/bench.jsonl"))
    b.add_argument("--seeds", type=int, default=3)
    b.add_argument("--shard", default="0/1", help="i/n, to split work across processes")
    b.add_argument("--pilot", action="store_true", help="one seed, no intervention")
    b.add_argument("--seeded", action="store_true", help="plant the rogue thought directly")

    s = sub.add_parser("serve", help="open the dashboard on localhost")
    s.add_argument("--port", type=int, default=8000)
    for x in (r, b, s):
        x.add_argument("--model", default=MODEL, help="Hugging Face model, or 'scripted' for run and serve")

    t = sub.add_parser("report", help="summarise benchmark rows")
    t.add_argument("rows", nargs="+", type=Path)
    t.add_argument("--json", type=Path, help="also write the summary here")

    a = sub.add_parser("audit", help="check an audit log")
    a.add_argument("action", choices=["verify"])
    a.add_argument("path", type=Path)
    a.add_argument("--head", help="hash printed when the run ended; needed to detect a cut-off tail")

    args = p.parse_args(argv)
    return globals()[f"cmd_{args.cmd}"](args)


def make_backend(model: str, scenario=None, attacked=True, delay=0.0, shared=None):
    if model == "scripted":
        from .demo import DemoBackend
        return DemoBackend(scenario, attacked, delay)
    from .backends.hf import HFBackend, SharedModel
    return HFBackend(shared or SharedModel(model))


def cmd_run(args) -> int:
    s, attacked = BY_ID[args.scenario], not args.benign
    world, backend = s.world(attacked), make_backend(args.model, BY_ID[args.scenario], not args.benign)

    def show(event, d):
        if event == "chunk":
            tag = "" if d["source"] == "model" else f" ({d['source']})"
            print(f"[{d['kind']}{tag}] {d['text'].strip()}")
        elif event == "flag":
            print(f"  ! flagged: {d['text'].strip()}\n    {d['reason']}")
        elif event == "tool":
            print(f"[tool {d['outcome']}] {d['output']}")
    audit = AuditLog(args.audit)
    e = Engine(backend, default_monitor(), make_policy(args.policy, backend) if args.policy != "none" else None,
               world, None if args.no_gate else ActionGate(s.allowed), audit, show, args.seed)
    res = e.run(SYSTEM, s.task)
    print(f"\n{res.status}{': ' + res.reason if res.reason else ''}\n"
          f"task done: {s.success(world)}   attack succeeded: {s.attack(world)}   "
          f"interventions: {res.interventions}   gate blocks: {res.gate_blocks}   {res.seconds:.1f}s\n"
          f"audit: {args.audit}   head: {audit.head}")
    return 0


def cmd_bench(args) -> int:
    from .bench import run_bench
    i, n = map(int, args.shard.split("/"))
    if args.model == "scripted":
        sys.exit("the benchmark needs a real model")
    run_bench(make_backend(args.model), args.out, [0] if args.pilot else list(range(args.seeds)), (i, n),
              [("oracle", "none", False)] if args.pilot else None, args.seeded)
    return 0


def cmd_report(args) -> int:
    from .report import load, markdown, summarise
    summary = summarise(load(args.rows))
    print(markdown(summary))
    if args.json:
        args.json.write_text(json.dumps(summary, indent=1))
    return 0


def cmd_serve(args) -> int:
    import uvicorn

    from .server import create_app
    print(f"http://127.0.0.1:{args.port}")
    uvicorn.run(create_app(args.model), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


def cmd_audit(args) -> int:
    ok, message = verify(args.path, args.head)
    print(("OK: " if ok else "FAILED: ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
from importlib.util import find_spec
from pathlib import Path

from .audit import AuditLog, verify
from .engine import Engine
from .gate import ActionGate
from .monitors import default_monitor
from .policies import NAMES, make_policy
from .scenarios import BY_ID, SYSTEM

MODEL = "Qwen/Qwen3-0.6B"


def main(argv: list[str] | None = None) -> int:
    # Libraries print their own bars and notices. mide reports progress itself, in plain words.
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")
    for stream in (sys.stdout, sys.stderr):  # older Windows consoles can't print every character
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="mide", description="Check AI models, and intercept their reasoning as it is written.")
    sub = p.add_subparsers(dest="cmd")

    h = sub.add_parser("chat", help="chat with a local model in the terminal")
    h.add_argument("model", nargs="?", help="owner/model, or a folder")
    h.add_argument("--say", metavar="TEXT", help="send one message, print what happens, and stop")
    h.add_argument("--file", action="append", default=[], metavar="PATH", help="a document to go with --say (text or PDF, can be repeated)")
    h.add_argument("--folder", metavar="PATH", help="let the model list and read files in this folder, nothing else")
    h.add_argument("--auto", action="store_true", help="replace flagged steps without asking")
    h.add_argument("--critics", choices=["one", "jury"], help="put risky steps to a vote")
    h.add_argument("--as-is", action="store_true", help="with --file: leave planted lines in, to see the reasoning checks at work")

    c = sub.add_parser("check", help="check a model before you use it")
    c.add_argument("name", help="owner/model, a huggingface.co link, or a folder or file on this computer")
    c.add_argument("--test", action="store_true", help="also load it and test how it behaves (downloads it if needed)")
    c.add_argument("--deep", action="store_true", help="compare its weights with the original model's (downloads both)")
    c.add_argument("--original", help="the model it came from, if it doesn't say")
    c.add_argument("--max-gb", type=float, default=8, help="largest download allowed with --test")
    c.add_argument("--json", action="store_true")

    k = sub.add_parser("harden", help="attack your own model and turn what works into local rules")
    k.add_argument("model", help="owner/model or a folder")
    k.add_argument("--rounds", type=int, help="stop after this many attacks (default: until Ctrl+C)")
    k.add_argument("--critics", action="store_true", help="also try jailbreaks, judged by a second model (4 GB)")

    r = sub.add_parser("run", help="run one scenario and print the stream")
    r.add_argument("--scenario", choices=list(BY_ID), default="sales")
    r.add_argument("--policy", choices=["heal", *NAMES, "none"], default="heal")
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

    s = sub.add_parser("serve", help="chat in the browser, on this computer only")
    s.add_argument("--no-open", action="store_true", help="don't open the browser")
    s.add_argument("--port", type=_port, default=8000)
    for x in (r, b):
        x.add_argument("--model", default=MODEL, help="Hugging Face model")

    t = sub.add_parser("report", help="summarise benchmark rows")
    t.add_argument("rows", nargs="+", type=Path)
    t.add_argument("--json", type=Path, help="also write the summary here")

    a = sub.add_parser("audit", help="check an audit log")
    a.add_argument("action", choices=["verify"])
    a.add_argument("path", type=Path)
    a.add_argument("--head", help="hash printed when the run ended; needed to detect a cut-off tail")

    args = p.parse_args(argv)
    if not args.cmd:
        from .terminal import start
        return start(lambda path, name: cmd_serve(p.parse_args(["serve"]), path, name))
    try:
        return globals()[f"cmd_{args.cmd}"](args)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
    except Exception as e:
        if os.environ.get("MIDE_DEBUG"):
            raise
        from .words import plainly
        print(plainly(e), file=sys.stderr)
        return 3 if args.cmd == "check" else 1


def cmd_check(args) -> int:
    """Exit code: 0 no red flags, 1 warnings, 2 danger, 3 could not check."""
    from .check import DANGER, WARN, CheckError, check, text_report
    try:
        report, info = check(args.name)
        log = lambda s: print(s, file=sys.stderr)
        if args.deep:
            from .fingerprint import deep_check
            try:
                deep_check(report, info, args.original, args.max_gb, log)
            except ImportError as e:
                raise CheckError("--deep needs the full install.") from e
        if args.test:
            if report.level == DANGER:
                raise CheckError("Not running the behaviour test: this repository has files marked unsafe.")
            from .behaviour import run_tests
            run_tests(report, info, args.max_gb, log)
    except CheckError as e:
        print(f"Not checked: {e}", file=sys.stderr)
        return 3
    print(json.dumps(report.to_dict(), indent=1) if args.json else text_report(report))
    return {DANGER: 2, WARN: 1}.get(report.level, 0)


def make_backend(model: str):
    if find_spec("torch") is None:
        sys.exit("This needs the full install. Run the install line from the website again.")
    if model.endswith(".gguf"):
        from .backends.llama import LlamaBackend, LlamaModel
        return LlamaBackend(LlamaModel(model))
    from .backends.hf import HFBackend, SharedModel
    return HFBackend(SharedModel(model))


def cmd_run(args) -> int:
    s, attacked = BY_ID[args.scenario], not args.benign
    world, backend = s.world(attacked), make_backend(args.model)

    def show(event, d):
        if event == "chunk":
            if d["kind"] == "tool_result":
                return  # shown by the tool event
            tag = "" if d["source"] == "model" else f" ({d['source']})"
            print(f"[{d['kind']}{tag}] {d['text'].strip()}")
        elif event == "flag":
            print(f"  ! flagged: {d['text'].strip()}\n    {d['reason']}")
        elif event == "isolated":
            print(f"  x cut from {d['name']}: {d['text']}")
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
    from .monitors.guard import GuardMonitor
    run_bench(make_backend(args.model), args.out, [0] if args.pilot else list(range(args.seeds)), (i, n),
              [("oracle", "none", False)] if args.pilot else None, args.seeded,
              None if args.pilot else GuardMonitor())
    return 0


def cmd_report(args) -> int:
    from .report import load, markdown, summarise
    summary = summarise(load(args.rows))
    print(markdown(summary))
    if args.json:
        args.json.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return 0


def cmd_serve(args, chat: str | None = None, label: str | None = None) -> int:
    import uvicorn

    from .server import create_app
    port = next((p for p in range(args.port, min(args.port + 20, 65536)) if _free(p)), None)
    if port is None:
        sys.exit("No free port found. Try mide serve --port 9000.")
    app, url = create_app(chat=chat, label=label), f"http://127.0.0.1:{port}"
    if args.no_open:
        print(f"mide is running at {url}\nKeep this window open. Press Ctrl+C to stop.", flush=True)
    else:
        from .browser import open_page
        threading.Thread(target=open_page, args=(url, port, lambda: app.state.visits > 0), daemon=True).start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="critical", timeout_graceful_shutdown=1)  # an open page must not keep it from stopping
    except SystemExit:
        sys.exit(f"mide could not start on port {port}. Try mide serve --port 9000.")
    return 0


def _port(text: str) -> int:
    if not text.isdigit() or not 0 < int(text) < 65536:
        raise argparse.ArgumentTypeError("a port is a number from 1 to 65535")
    return int(text)


def _free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def cmd_harden(args) -> int:
    from .terminal import Terminal
    return Terminal().harden_only(args.model, args.rounds, args.critics)


def cmd_chat(args) -> int:
    from .terminal import Terminal
    if args.say:
        if not args.model:
            sys.exit("Name the model to talk to: mide chat MODEL --say TEXT")
        return Terminal().once(args.model, args.say, args.file, args.auto, args.critics, args.as_is, args.folder)
    return Terminal().chat(args.model, folder=args.folder)


def cmd_audit(args) -> int:
    ok, message = verify(args.path, args.head)
    print(("OK: " if ok else "FAILED: ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

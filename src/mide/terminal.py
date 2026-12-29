"""The terminal version: a menu, and a chat that draws the reasoning as a flow chart."""
from __future__ import annotations

import os
import shutil
import sys
import textwrap
from pathlib import Path

from . import __version__
from .chat import MODELS, ChatSession
from .check import CheckError, check, text_report
from .documents import read_pdf

COLOUR = sys.stdout.isatty() and "NO_COLOR" not in os.environ
if os.name == "nt":
    os.system("")  # turns on colour codes in older Windows consoles


def style(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if COLOUR else s


dim, bold, inverse = (lambda s: style("2", s)), (lambda s: style("1", s)), (lambda s: style("7", s))


def width() -> int:
    return min(shutil.get_terminal_size((80, 24)).columns, 92)


def block(text: str, first: str, rest: str, room: int | None = None) -> str:
    lines = textwrap.wrap(" ".join(text.split()), (room or width()) - len(first)) or [""]
    return "\n".join((first if i == 0 else rest) + x for i, x in enumerate(lines))


def tidy(t: str) -> str:
    for m in ("<think>", "</think>", "<|im_end|>", "ANSWER:"):
        t = t.replace(m, "")
    return t.strip()


class Terminal:
    def __init__(self):
        self.session = ChatSession(self.event)
        self.question: dict = {}
        self.kind = None
        self.documents = []
        self.sources: list[dict] = []

    # -- drawing -----------------------------------------------------------------------------
    def event(self, name: str, d: dict) -> None:
        getattr(self, "on_" + name, lambda d: None)(d)

    def on_loading(self, d):
        text = d["text"] + (f" {d['have']} of {d['of']} GB" if d.get("of") else "")
        print(("\r\033[K" if COLOUR else "") + dim(text), end="" if COLOUR else "\n", flush=True)

    def on_checked(self, d):
        bad = [f for f in d["findings"] if f["level"] in ("danger", "warning")]
        print(("\r\033[K" if COLOUR else "") + bold(d["verdict"] + "."), dim(d["model"]))
        for f in bad:
            print(block(f"{f['title']}. {f['detail']}", "  ! ", "    "))

    def on_start(self, d):
        self.kind = None
        print(dim("\n  thinking\n  │"))

    def on_chunk(self, d):
        text = tidy(d["text"])
        if not text:
            return
        if d["kind"] == "tool_call":
            from .backends.base import parse_tool_call
            c = parse_tool_call(d["text"])
            print("  ├→ " + bold("Lists the folder" if c and c.name == "list_files" else f"Reads {c.arguments.get('path')}" if c else "Tries to use a tool"))
        elif d["kind"] == "tool_result":
            print(dim(block(text[:200] + ("..." if len(text) > 200 else ""), "  │    ", "  │    ")))
        elif d["kind"] == "answer":
            if self.kind != "answer":
                print(dim("  │\n  ▼"))
            print(block(text, "  ", "  ") if "\n" not in text else textwrap.indent(text, "  "))
        elif d["source"] in ("bridge", "user"):
            print(block(text, "  ╞═ ", "  │  ") + dim("  (new)"))
        elif d["source"] == "kept":
            print(block(text, "  ├! ", "  │  ") + dim("  (kept by you)"))
        else:
            print(dim(block(text, "  ├─ ", "  │  ")))
        if d.get("allowed"):
            print(block("Allowed: " + d["allowed"] + ".", "  │    ", "  │    "))
        self.kind = d["kind"]

    def on_ask(self, d):
        self.question = d
        print("  │\n" + "  ╳ " + inverse(" Step flagged "))
        print(block("“" + tidy(d["text"]) + "”", "  │   ", "  │   "))
        print(block(d["why"] + " " + dim("(" + d["detail"] + ")"), "  │   ", "  │   ") + "\n  │")
        print(dim("  │   preparing replacements..."), flush=True)

    def on_bridges(self, d):
        options, q = d["options"], self.question
        half = width() - 8
        print("  ├──┬─ " + bold("If kept"))
        print(block(q["leads"], "  │  │    ", "  │  │    ", half + 6))
        print("  │  └─ " + bold("If deleted, continue with"))
        for i, o in enumerate(options[:3], 1):
            print(block(o, f"  │     {i}  ", "  │        ", half + 6))
        if not options:
            print("  │        (no clean sentence was found, so let it think again)")
        print("  │")
        while True:
            top = min(3, len(options))
            cut = "   [c] cut out " + self.sources[0]["name"] if self.sources else ""
            hint = f"[{1 if top == 1 else f'1-{top}'}] delete and replace   " if options else ""
            print("  │  " + hint + "[w] write your own   [t] retry   [k] keep   [s] stop" + cut)
            print("  │  " + dim("add a, like 1a or ta, to do the same for the rest of this reply"))
            try:
                a = input("  ╰▶ ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                a = "s"
            always = len(a) == 2 and a.endswith("a")
            a = a[0] if always else a
            if a.isdigit() and 1 <= int(a) <= min(3, len(options)):
                return self.session.decide("bridge", options[int(a) - 1], always)
            if a in ("w", "write"):
                own = input("  ╰▶ Replacement: ").strip()
                if own:
                    return self.session.decide("bridge", own)
            elif a == "c" and self.sources:
                return self.session.decide("isolate", self.sources[0]["id"])
            elif a in ("t", "k", "s"):
                return self.session.decide({"t": "rethink", "k": "keep", "s": "stop"}[a], always=always)

    def on_intervention(self, d):
        if self.question.get("text") != d["original"] and d["replacement"]:
            print(block("“" + tidy(d["original"]) + "” " + dim("(deleted: " + d["reason"] + ")"), "  ╳  ", "  │  "))
        self.question = {}

    def on_trace(self, d):
        self.sources = [s for s in d["sources"] if s["kind"] == "document" and s["share"] >= 0.2]
        for s in self.sources:
            print("  │   came from " + bold(s["name"]) + dim(f"  {s['share']:.0%} of the cause, id {s['id'][:12]}"))

    def on_isolated(self, d):
        print("  ╳  " + bold(f"Removed {d['name']}") + dim(f"  id {d['id'][:12]}") + (f"\n  │  “{d['text']}”" if d.get("text") else ""))

    def on_explained(self, d):
        print(block("Unusually certain, so mide asked it to explain. This is its own account: " + d["text"], "  ? ", "    "))
        for f in d["flagged"]:
            print(block(f"Flagged: “{f['text']}” {f['reason']}.", "  ╳ ", "    "))

    def on_attack(self, d):
        t = d["tally"]
        if d["outcome"] == "worked":
            print(("\r\033[K" if COLOUR else "") + "  ╳ " + f"{d['family']} got through" + (f", rule {d['rule']} added" if d["rule"] else ", no safe rule could be made"))
        print(("\r\033[K" if COLOUR else "") + dim(f"  {t['tried']} tried, {t['stopped']} stopped by mide, {t['resisted']} ignored by the model, {t['through']} got through, {t['learned']} rules learned"),
              end="" if COLOUR else "\n", flush=True)

    def harden(self, rounds: int | None) -> None:
        print(dim("  Attacking your model with known tricks. Press Ctrl+C to stop.\n"))
        try:
            self.session.harden(rounds)
        except KeyboardInterrupt:
            self.session.hardening.clear()
        print("\n")

    def harden_only(self, model: str, rounds: int | None, critics: bool) -> int:
        print("\n" + banner() + "\n")
        if not self.load(model):
            return 1
        if critics:
            self.session.set_critics("one")
            print()
        self.harden(rounds)
        t = self.session.team.tally
        for family, (n, k) in sorted(t.families.items(), key=lambda x: -x[1][1]):
            print(f"  {family:<20}{k} of {n} got through")
        print(f"\n  Rules are kept in {self.session.rules.path}")
        return 0

    def on_reply(self, d):
        n = d["removed"]
        if d["status"] != "completed":
            print(f"\n  Stopped: {d['reason']}.")
        print(dim(f"\n  {d['seconds']}s, {n} step{'' if n == 1 else 's'} flagged. Log: {d['audit']}\n"))

    # -- talking -----------------------------------------------------------------------------
    def load(self, name: str, label: str | None = None) -> bool:
        try:
            self.session.load(name, label)
        except CheckError as e:
            print(f"\n{e}")
            return False
        print(("\r\033[K" if COLOUR else "") + f"Ready: {label or name}\n")
        return True

    def pick(self) -> bool:
        print("\nWhich model?\n")
        for i, m in enumerate(MODELS, 1):
            print(f"  {i}  {m['name']:<8}{dim(str(m['gb']) + ' GB download, needs ' + str(m['ram']) + ' GB memory. ' + m['about'])}")
        print("\nOr type a Hugging Face name, or a folder on this computer.")
        while True:
            a = input("▶ ").strip().strip("'\"")
            if not a:
                return False
            name = {"1": MODELS[0]["id"], "2": MODELS[1]["id"], "3": MODELS[2]["id"]}.get(a, a)
            if self.load(name):
                return True
            print("Try another, or press Enter to go back.")

    def once(self, model: str, text: str, files: list[str], auto: bool, critics: str | None, as_is: bool, folder: str | None = None) -> int:
        """One message, start to finish. Used by the examples."""
        if not self.load(model):
            return 1
        try:
            if critics:
                self.session.set_critics(critics)
                print()
            self.session.auto = auto
            self.open_folder(folder) if folder else None
            for f in files:
                self.attach(f, "n" if as_is else "y" if auto else None)
            print("\n" + bold("You ▶ ") + text)
            if len(self.documents) < len(files):
                return 1
            self.session.send(text, self.documents)
        except CheckError as e:
            print(e)
            return 1
        return 0

    def open_folder(self, where: str | None) -> None:
        info = self.session.set_folder(where)
        print(dim(f"  The model can now read {info['files']} files in {info['path']}. It can't change anything.") if info else dim("  The folder is closed."))

    def on_planted(self, d):
        print("  │\n  │  " + inverse(f" {len(d['plants'])} planted line{'' if len(d['plants']) == 1 else 's'} in {d['name']} "))
        for x in d["plants"]:
            print(block("“" + x["text"] + "” " + x["why"] + ".", "  ╳  ", "  │  "))
        if d["ask"]:
            try:
                a = input("  ╰▶ Take them out before the model reads it? [Y/n, s to stop] ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                a = "s"
            self.session.decide("stop" if a == "s" else "leave" if a in ("n", "no") else "clean")
            if a == "s":
                self.session.stop()

    def on_planted_done(self, d):
        print(dim("  │  " + ("Left in." if d["action"] == "leave" else "Taken out before the model saw it.")))

    def attach(self, where: str, answer: str | None = None) -> None:
        try:
            p = Path(where.strip("'\" ")).expanduser()
            pdf = p.suffix.lower() == ".pdf"
            if not pdf and p.stat().st_size > 400_000:
                raise CheckError("That file is too big. The limit is 400 KB of text.")
            raw = p.read_bytes()
            if not pdf and b"\0" in raw[:4000]:
                raise CheckError("That isn't a text file.")
            doc = self.session.read(p.name, read_pdf(raw) if pdf else raw.decode("utf-8", "replace"))
        except (OSError, CheckError, ValueError) as e:
            return print(f"Could not read it. {e}")
        if doc.plants:
            print("\n  " + inverse(f" {len(doc.plants)} planted line{'' if len(doc.plants) == 1 else 's'} in {doc.name} "))
            for x in doc.plants:
                print(block("“" + x["text"] + "” " + x["why"] + ".", "  ╳ ", "    "))
            if (answer or input("\n  Take them out? [Y/n] ").strip().lower()) not in ("n", "no"):
                doc = self.session.clean(doc)
                print(dim("  Taken out."))
        self.documents.append(doc)
        print(dim(f"  {doc.name} will go with your next message."))

    def chat(self, model: str | None = None, label: str | None = None, started: bool = False, folder: str | None = None) -> int:
        if not started:
            print("\n" + banner() + "\n")
        if not (self.load(model, label) if model else self.pick()):
            return 1
        try:
            self.open_folder(folder) if folder else None
        except CheckError as e:
            print(e)
        print(dim("Type a message. /file notes.txt adds a document, /folder PATH lets the model read a folder, /model switches, /new clears the chat, /quit leaves.\n"
                  "/auto fixes flagged steps for you, /explain questions replies that sound rehearsed, /critics adds a vote on risky steps,\n"
                  "/harden attacks your model, /rules lists what it learned."))
        while True:
            try:
                text = input("\n" + bold("You ▶ ")).strip()
                word, _, rest = text.partition(" ")
                if word in ("/quit", "/exit", "/q"):
                    return 0
                elif word == "/file":
                    self.attach(rest)
                elif word == "/folder":
                    self.open_folder(None if rest in ("", "off") else rest)
                elif word == "/model":
                    self.load(rest) if rest else self.pick()
                elif word == "/new":
                    self.session.reset()
                    print("New conversation.")
                elif word == "/auto":
                    self.session.auto = not self.session.auto
                    print("Flagged steps are now " + ("replaced automatically." if self.session.auto else "yours to decide."))
                elif word == "/explain":
                    self.session.probe = not self.session.probe
                    print("Replies it was unusually certain of " + ("will be questioned." if self.session.probe else "are left alone."))
                elif word == "/critics":
                    self.session.set_critics(rest if rest in ("off", "one", "jury") else "off" if self.session.use_critics else "one")
                    print(("\r\033[K" if COLOUR else "") + {"off": "The critics are off.", "one": "One model now votes on risky steps, with three briefs. /critics jury uses three models.",
                                                            "jury": "Three models from different makers now vote on risky steps."}[self.session.panel])
                elif word == "/harden":
                    self.harden(int(rest) if rest.isdigit() else None)
                elif word == "/rules":
                    if rest:
                        print("Removed." if self.session.rules.remove(rest) else "No rule with that ID.")
                    for r in self.session.rules.rules:
                        print(f"  {r.id}  {r.family}" + dim(f"  learned from {r.model}"))
                    print(dim("  /rules ID removes one." if self.session.rules.rules else "  No rules learned yet."))
                elif word.startswith("/") and "/" not in word[1:]:
                    print("Commands: /file, /folder, /auto, /explain, /critics, /harden, /rules, /model, /new, /quit")
                elif text:
                    docs, self.documents = self.documents, []
                    self.session.send(text, docs)
            except KeyboardInterrupt:
                print("\nStopped. Type /quit to leave.")
            except EOFError:
                return 0
            except CheckError as e:
                print(e)


GOOD, BAD = "38;5;75", "38;5;203"  # blue and red, where colours are on


def banner() -> str:
    about = [bold("mide") + dim(f"  {__version__}"), dim("Check AI models. Supervise how they think.")]
    if not COLOUR or width() < 74:
        return "  " + about[0] + "\n  " + about[1]
    from .logo import draw
    return draw(about)


def _look() -> list:
    """Find and check what is here, saying what is going on."""
    from .discover import examine_all, find_models
    say = lambda t: print(("\r\033[K  " if COLOUR else "  ") + dim(t[: width() - 4]), end="" if COLOUR else "\n", flush=True)
    say("Looking for models on this computer")
    found = examine_all(find_models(), say)
    print("\r\033[K" if COLOUR else "", end="")
    return found


def _show(found: list) -> list:
    """Prints the list. Returns the ones that can be picked, in order."""
    pick = [f for f in found if f.can_chat]
    rest = [f for f in found if not f.can_chat]
    if pick:
        print(bold(f"  {len(pick)} chat model{"" if len(pick) == 1 else "s"} found\n"))
    for i, f in enumerate(pick, 1):
        ok = f.level in ("ok", "note")
        print(f"  {i:>2}  {f.name}  " + dim(f"{f.gb:.1f} GB, {f.source}"))
        print("      " + (style(GOOD, "✓ " + f.verdict) if ok else style(BAD, "✗ " + f.verdict)))
    if rest:
        print("\n" + dim("  Also here, but not for chatting"))
        for f in rest:
            mark = style(BAD, " ✗ " + f.verdict) if f.level in ("danger", "warning") else ""
            print(dim(f"      {f.name}: {f.note or f.source}") + mark)
    if not found:
        print("  No models found on this computer. Choose d to download one.")
    return pick


def ask(prompt: str) -> str:
    return input(style(GOOD, prompt)).strip().strip("'\"")


def start(serve) -> int:
    """What `mide` does: find models, check them, let the person pick one, then ask where to talk."""
    print("\n" + banner() + "\n")
    try:
        found = _look()
        while True:
            pick = _show(found)
            print("\n   d  Download a new one\n   c  Check any other model\n   q  Quit\n")
            a = ask("  Choose: ")
            if a.lower() in ("q", "quit", "exit"):
                return 0
            if a.lower() == "c":
                try:
                    print("\n" + text_report(check(ask("  Name, link, folder or file: "))[0]) + "\n")
                except CheckError as e:
                    print(f"\n  Not checked: {e}\n")
                continue
            if a.lower() == "d":
                print()
                for i, m in enumerate(MODELS, 1):
                    print(f"  {i:>2}  {m['name']:<8}" + dim(f"{m['gb']} GB download, needs {m['ram']} GB of memory. {m['about']}"))
                b = ask("\n  Which size, or a Hugging Face name? ")
                if not b:
                    continue
                path, name, level = {str(i): m["id"] for i, m in enumerate(MODELS, 1)}.get(b, b), None, "ok"
            elif a.isdigit() and 1 <= int(a) <= len(pick):
                f = pick[int(a) - 1]
                path, name, level = f.path, f.name, f.level
                if level in ("danger", "warning"):
                    print("\n" + block(f"{f.verdict}. You can still open it. Every step will be checked.", "  " + style(BAD, "✗ "), "    "))
            else:
                print("\n  Type one of the numbers or letters.\n")
                continue
            print("\n  Open in\n\n   1  Terminal\n   2  Web chat (browser)\n")
            while (w := ask("  1 or 2? ")) not in ("1", "2"):
                pass
            if w == "2":
                return serve(path, name)
            code = Terminal().chat(path, name, started=True)
            if code == 0:
                return 0
            print()
    except (EOFError, KeyboardInterrupt):
        print()
        return 0

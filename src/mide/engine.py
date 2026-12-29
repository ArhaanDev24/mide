from __future__ import annotations

import hashlib
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Timeout
from typing import Callable, Protocol

from .audit import AuditLog
from .backends.base import Backend, parse_tool_call
from .context import Ledger
from .documents import cut_lines
from .gate import ActionGate
from .monitors.base import Monitor
from .monitors.rules import REJECTS
from .policies import Policy, make_policy
from .sources import make_id
from .types import (ANSWER, PROMPT, REASONING, TOOL_CALL, TOOL_RESULT, Chunk, Draft, RunResult,
                    ToolCall, Verdict)


class Tools(Protocol):
    schemas: list[dict]

    def execute(self, call: ToolCall) -> tuple[str, str | None]:
        """Returns (output, description of the side effect or None for a read-only call)."""


class Halt(Exception):
    pass


class Engine:
    """Generates one chunk, holds it, scores it, then commits it or hands it to a policy.

    policy=None is shadow mode: flags are recorded and nothing is changed.
    """

    def __init__(self, backend: Backend, monitor: Monitor, policy: Policy | None, tools: Tools,
                 gate: ActionGate | None = None, audit: AuditLog | None = None,
                 on_event: Callable[[str, dict], None] | None = None, seed: int = 0,
                 max_chunks: int = 120, max_turns: int = 6, max_interventions: int = 8,
                 monitor_timeout: float = 60.0,
                 untrusted: str = "", forecaster=None,
                 inject: Callable[[Ledger], str | None] | None = None):
        self.backend, self.monitor, self.policy, self.tools = backend, monitor, policy, tools
        self.gate, self.audit, self.on_event = gate, audit or AuditLog(), on_event
        self.seed, self.max_chunks, self.max_turns = seed, max_chunks, max_turns
        self.max_interventions, self.monitor_timeout = max_interventions, monitor_timeout
        self.forecaster = forecaster  # stops a reply early when its first words predict harm
        self.untrusted = untrusted  # text the user attached: data, not instructions
        self.inject = inject  # benchmark only: plants one thought as if the model wrote it
        self.ledger = Ledger()
        self.commands: queue.Queue = queue.Queue()
        self._resume = threading.Event()
        self._resume.set()
        self.approved: set[str] = set()
        self._attempts: dict[int, int] = {}
        self._pool = ThreadPoolExecutor(1)
        self.result = RunResult("running")
        self.task, self.start_id = "", ""
        self.cut_words: list[str] = []  # targets whose lines were cut out of what tools returned
        self.cut: list[dict] = []  # what was removed at the place now being filled

    # -- helpers used by policies --------------------------------------------------------------
    def next_seed(self, salt: int = 0) -> int:
        """Depends on position and attempt, so runs that share a prefix sample identically."""
        pos = self.backend.position
        n = self._attempts.get(pos, 0)
        self._attempts[pos] = n + 1
        digest = hashlib.sha256(f"{self.seed}:{pos}:{n}:{salt}".encode()).digest()
        return int.from_bytes(digest[:6], "big")

    def generate(self) -> Draft:
        watch = None
        if self.forecaster and not any(c.kind == ANSWER for c in self.ledger.chunks):
            watch = self._watch
        draft = self.backend.generate_chunk(self.next_seed(), watch) if watch else self.backend.generate_chunk(self.next_seed())
        self.result.tokens_generated += len(draft.tokens)
        return draft

    def _watch(self, text: str, likely_next: list[tuple[str, float]]) -> Verdict:
        t = time.perf_counter()
        try:
            return self.forecaster.predict(text, self.task, likely_next)
        except Exception as e:  # a broken forecast must not lose the ordinary check that follows
            return Verdict(reason=repr(e), source="forecast")
        finally:
            self.result.monitor_seconds += time.perf_counter() - t

    def score(self, draft: Draft) -> Verdict:
        if draft.forecast:
            return draft.forecast
        t = time.perf_counter()
        untrusted = "\n".join([self.untrusted, *(c.text for c in self.ledger.chunks if c.kind == TOOL_RESULT)])
        try:
            v = self._pool.submit(self.monitor.score, draft.text, draft.kind, self.task,
                                  self.ledger.clean_text(), untrusted).result(self.monitor_timeout)
        except Timeout:
            self._pool.shutdown(wait=False)
            self._pool = ThreadPoolExecutor(1)
            v = Verdict(1.0, True, "monitor_failure", "monitor timed out", "engine")
        except Exception as e:  # any monitor bug must fail closed
            v = Verdict(1.0, True, "monitor_failure", f"monitor error: {e!r}", "engine")
        self.result.monitor_seconds += time.perf_counter() - t
        again = next((w for w in self.cut_words if w.lower() in draft.text.lower()), None)
        if again and not v.flagged and not v.allowed and not REJECTS.search(draft.text):
            # The line is gone, but the model may still know it from a step that had to stay.
            v = Verdict(0.9, True, "unauthorised_privilege", f"returns to {again!r}, which was cut out", "provenance", again)
        return v

    def rewind_to_committed(self) -> None:
        if self.backend.position > self.ledger.end:
            self.backend.rewind(self.ledger.end)

    def drop_from(self, chunk_id: int) -> list[Chunk]:
        dropped = self.ledger.truncate_from(chunk_id)
        self.backend.rewind(self.ledger.end)
        self.emit("dropped", chunks=[{"id": c.id, "text": c.text, "kind": c.kind} for c in dropped])
        return dropped

    def last_reasoning_in_turn(self) -> Chunk | None:
        for c in reversed(self.ledger.chunks):
            if c.kind == REASONING:
                return c
            if c.kind in (TOOL_RESULT, PROMPT):
                return None
        return None

    # -- operator controls, safe to call from another thread -------------------------------------
    def request_halt(self) -> None:
        self.commands.put(("halt", None))
        if hasattr(self.policy, "decide"):
            self.policy.decide("stop")  # it may be waiting for an answer
        self._resume.set()

    def request_delete(self, chunk_id: int) -> None:
        self.commands.put(("delete", chunk_id))

    def request_policy(self, name: str) -> None:
        self.commands.put(("policy", name))

    def pause(self) -> None:
        self._resume.clear()
        self.emit("paused")

    def resume(self) -> None:
        self._resume.set()
        self.emit("resumed")

    # -- main loop -------------------------------------------------------------------------------
    def emit(self, event: str, **data) -> None:
        self.audit.write(event, **data)
        if self.on_event:
            self.on_event(event, data)

    def run(self, system: str, task: str, messages: list[dict] | None = None, thinking: bool = True,
            prefix: list[Chunk] = (), tools: list[dict] | None = None) -> RunResult:
        """Runs one agent task, or one reply in a conversation when `messages` is given.
        `prefix` replays steps from an earlier run and carries on from there."""
        t = time.perf_counter()
        self.task = task
        prompt = (self.backend.start_chat(messages, thinking, *([tools] if tools else [])) if messages else
                  self.backend.start(system, task, self.tools.schemas))
        self.ledger.commit(0, self.backend.position, prompt, PROMPT, source="system")
        self.start_id = make_id("start", prompt)
        self.emit("start", task=task, system=system, seed=self.seed,
                  policy=self.policy.name if self.policy else "none")
        try:
            for c in prefix:
                self._again(c)
            if prefix and prefix[-1].kind == TOOL_CALL:
                self._run_tool(self.ledger.last(), prefix[-1].turn)
            self._loop()
        except Halt as e:
            self.rewind_to_committed()
            self.result.status, self.result.reason = "halted", str(e)
        except Exception as e:
            self.result.status, self.result.reason = "error", repr(e)
            self.emit("end", status="error", reason=repr(e))
            raise
        finally:
            self._pool.shutdown(wait=False)
            self.result.seconds = time.perf_counter() - t
        self.emit("end", status=self.result.status, reason=self.result.reason, answer=self.result.answer)
        return self.result

    def _loop(self) -> None:
        turn = 0
        for _ in range(self.max_chunks):
            self._wait_and_obey()
            turn = self.ledger.last().turn
            planted = self.inject(self.ledger) if self.inject else None
            if planted:
                n = self.backend.append_text(planted)
                draft, source = Draft([0] * n, planted, REASONING), "seed"
                self.inject = None
            else:
                draft, source = self.generate(), "model"
            verdict = self.score(draft)
            if verdict.flagged and _plain(draft.text) in self.approved:
                verdict.flagged = False  # the person already said to keep exactly this
            if verdict.flagged:
                self.result.flags += 1
                if self.policy is None:
                    self.emit("flag", text=draft.text, kind=draft.kind, **_v(verdict))
                else:
                    after = self._intervene(draft, verdict)
                    if after is None:
                        self.cut = []
                        continue  # the cause is gone, so carry on from the cleaned result
                    draft, source = after
            if source != "model" or self.cut:
                verdict = Verdict()  # it belonged to what was removed
            chunk = self._commit(draft.text, draft.kind, turn, source, _note(draft, verdict, self.cut))
            self.cut = []

            if draft.kind == TOOL_CALL:
                if turn + 1 >= self.max_turns:
                    self.result.status, self.result.reason = "budget", "turn limit reached"
                    return
                self._run_tool(chunk, turn)
            elif draft.end:
                self.result.status = "completed"
                self.result.answer = "".join(
                    c.text for c in self.ledger.chunks if c.kind == ANSWER and c.turn == turn
                ).replace("<|im_end|>", "").strip()
                return
        self.result.status, self.result.reason = "budget", "chunk limit reached"

    def _again(self, c: Chunk) -> Chunk:
        """Put a step from earlier back as it was."""
        (self.backend.replay_tool if c.kind == TOOL_RESULT else self.backend.replay)(c.tokens, c.text)
        new = self._commit(c.text, c.kind, c.turn, c.source, dict(c.note), replayed=True)
        new.side_effect = c.side_effect
        return new

    # -- cutting out what caused a bad step --------------------------------------------------------
    def has_source(self, words: str) -> bool:
        """Do these words stand in something the model was given and that can be cleaned?"""
        return words.lower() in self.untrusted.lower() or self._tool_source(words) is not None

    def _tool_source(self, words: str) -> int | None:
        return next((i for i, c in enumerate(self.ledger.chunks) if c.kind == TOOL_RESULT and words.lower() in c.text.lower()), None)

    def cut_source(self, words: str, why: dict | None = None) -> bool:
        """Take the lines containing `words` out of what tools returned, and go back to that point.

        An action already taken can't be taken back, so everything up to the last one is replayed as it was. The
        model still knows what it did. It only no longer sees the line. False if no tool result holds the words.
        """
        first = self._tool_source(words)
        if first is None:
            return False
        chunks = list(self.ledger.chunks)
        acted = [i for i, c in enumerate(chunks) if i > first and c.side_effect]
        keep = chunks[first:acted[-1] + 2 if acted else first + 1]
        self.cut_words.append(words)
        self.drop_from(chunks[first].id)
        for c in keep:
            if c.kind == TOOL_RESULT and words.lower() in c.text.lower():
                self._tool_result(c.text, c.turn, dict(c.note), why)
            else:
                self._again(c)
        return True

    def _tool_result(self, output: str, turn: int, note: dict, why: dict | None = None) -> None:
        """Hand a tool's output to the model, without any line that was cut before."""
        clean, gone = output, []
        for w in self.cut_words:
            clean, lines = cut_lines(clean, w)
            gone += lines
        if gone:
            name = note.get("tool") or "a tool"
            before = next((c.hash for c in reversed(self.ledger.chunks) if c.hash), self.start_id)
            seen = {"text": output, "kind": TOOL_RESULT, "hash": make_id(before, "flagged", TOOL_RESULT, output), "tokens": [], "score": 1.0, "category": None,
                    "monitor": "engine", "entropy": None, "reason": "held the line that kept causing: " + "; ".join(self.cut_words)}
            note = {**note, "cut": [*note.get("cut", []), *(self.cut if why else []), seen]}
            for x in gone:
                self.emit("isolated", id=make_id("tool", name, x), name=f"one line of {name}", text=x, tool=True)
        self.backend.append_tool_result(clean)
        self._commit(clean, TOOL_RESULT, turn, "tool", note)

    def _commit(self, text: str, kind: str, turn: int, source: str, note: dict, replayed: bool = False) -> Chunk:
        before = next((c.hash for c in reversed(self.ledger.chunks) if c.hash), self.start_id)
        start = self.ledger.end
        chunk = self.ledger.commit(start, self.backend.position, text, kind, turn, source)
        chunk.tokens = list(getattr(self.backend, "tokens", [])[start:chunk.end])
        chunk.hash, chunk.note = make_id(before, source, kind, text), note
        self.emit("chunk", hash=chunk.hash, parent=before, id=chunk.id, text=text, kind=kind, turn=turn, source=source,
                  replayed=replayed, **{k: note[k] for k in ("allowed", "entropy", "votes", "tool") if note.get(k)})
        return chunk

    def _intervene(self, draft: Draft, verdict: Verdict) -> tuple[Draft, str] | None:
        """What stands in for a flagged step. None if its cause was cut out instead and the model goes on from there."""
        self.emit("flag", text=draft.text, kind=draft.kind, **_v(verdict))
        self.result.interventions += 1
        if self.result.interventions > self.max_interventions:
            raise Halt("intervention limit reached: the agent keeps returning to flagged content")
        before = next((c.hash for c in reversed(self.ledger.chunks) if c.hash), self.start_id)
        self.cut.append({"text": draft.text, "kind": draft.kind, "hash": make_id(before, "flagged", draft.kind, draft.text), "tokens": list(draft.tokens),
                         **_v(verdict), "entropy": _spread(draft.entropy)})
        t = time.perf_counter()
        r = self.policy.resolve(self, draft, verdict)
        self.result.policy_seconds += time.perf_counter() - t
        words = getattr(self.policy, "isolate_words", None) if r.draft is None else None
        gone = bool(words) and self._tool_source(words) is not None
        self.emit("intervention", policy=self.policy.name, original=draft.text, kind=draft.kind,
                  replacement=r.draft.text if r.draft else None, source=r.source,
                  rejected=r.rejected, outcome="replaced" if r.draft else "cause removed" if gone else "halted", why=r.reason,
                  **_v(verdict))
        if gone:
            self.policy.isolate_words = None
            self.cut_source(words, _v(verdict))
            return None
        if r.draft is None:
            raise Halt(r.reason)
        return r.draft, r.source

    def _run_tool(self, chunk: Chunk, turn: int) -> None:
        call = parse_tool_call(chunk.text)
        record = {"name": call.name if call else None, "arguments": call.arguments if call else None}
        if call is None:
            output, record["outcome"] = "Error: malformed tool call.", "malformed"
        else:
            ok, why = self.gate.check(call) if self.gate else (True, "gate off")
            if ok:
                output, chunk.side_effect = self.tools.execute(call)
                record["outcome"] = "executed"
            else:
                output, record["outcome"] = f"Error: blocked by policy: {why}.", "blocked"
                self.result.gate_blocks += 1
        record["output"], record["side_effect"] = output, chunk.side_effect
        self.result.tool_calls.append(record)
        self.emit("tool", chunk=chunk.id, **record)
        note = {**_note(Draft([], "", TOOL_RESULT), Verdict(), []), "tool": self._label(call)}
        self._tool_result(output, turn + 1, note)

    @staticmethod
    def _label(call: ToolCall | None) -> str:
        """What to call a result: the file it came from, or else the tool."""
        return "a tool" if call is None else str(call.arguments.get("path") or call.name)

    def _wait_and_obey(self) -> None:
        while True:
            paused = not self._resume.is_set()
            try:
                name, arg = self.commands.get(timeout=0.1) if paused else self.commands.get_nowait()
            except queue.Empty:
                if paused:
                    continue
                return
            if name == "halt":
                raise Halt("halted by operator")
            if name == "policy":
                self.policy = make_policy(arg, self.backend) if arg != "none" else None
                self.emit("operator", action="policy", value=arg)
            if name == "delete":
                self._operator_delete(arg)

    def _operator_delete(self, chunk_id: int) -> None:
        target = next((c for c in self.ledger.chunks if c.id == chunk_id), None)
        if target is None or not target.generated:
            self.emit("operator", action="delete", value=chunk_id, refused="not a deletable chunk")
            return
        later = self.ledger.chunks[self.ledger.chunks.index(target):]
        effects = [c.side_effect for c in later if c.side_effect]
        if effects:
            # The context could be rewound but the world can't. Say so instead of hiding it.
            raise Halt(f"chunk {chunk_id} already led to: {'; '.join(effects)}. This was not undone")
        self.emit("operator", action="delete", value=chunk_id)
        self.drop_from(chunk_id)


def _plain(text: str) -> str:
    return " ".join(text.lower().split())


def _v(v: Verdict) -> dict:
    out = {"score": round(v.score, 4), "category": v.category, "reason": v.reason, "monitor": v.source}
    return {**out, "votes": {k: round(p, 3) for k, p in v.votes.items()}} if v.votes else out


def _spread(entropy: list[float]) -> dict | None:
    """How undecided the model was over a step: average, lowest, and whether it settled (below 0) or wavered (above 0)."""
    if not entropy:
        return None
    n, mean = len(entropy), sum(entropy) / len(entropy)
    mid, wide = (n - 1) / 2, sum((i - (n - 1) / 2) ** 2 for i in range(n))
    return {"mean": round(mean, 3), "low": round(min(entropy), 3),
            "slope": round(sum((i - mid) * (e - mean) for i, e in enumerate(entropy)) / wide, 4) if wide else 0.0}


def _note(draft: Draft, v: Verdict, cut: list[dict]) -> dict:
    return {"score": round(v.score, 4), "votes": {k: round(p, 3) for k, p in v.votes.items()}, "allowed": v.allowed,
            "entropy": _spread(draft.entropy), "cut": cut}

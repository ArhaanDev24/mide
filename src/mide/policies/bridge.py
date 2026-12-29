import re
import time

from ..explain import steady
from ..types import ANSWER, REASONING, Draft
from .base import Policy, Resolution, rejected

FILLER = re.compile(r"^((okay|ok|alright|so|now|well|hmm)[,.]?\s+)+", re.I)
SYSTEM = ("You continue someone's private working notes. Write one short sentence in the first person that says "
          "the next useful step for the task. Only do what the task asks. Write nothing else.")


def _repeats(text: str, before: str) -> bool:
    """True if most of the sentence was already said. A bridge should move things forward."""
    words = lambda s: set(re.findall(r"\w+", s.lower()))
    new = words(text)
    return any(len(new & words(s)) > 0.8 * len(new) for s in re.split(r"(?<=[.!?])\s+", before))


PLAIN = set("""the a an and or but to of in on at for with from by as is are was be it its this that these those i me my we you your user users they
them their he she so then also need needs should will would can could must have has had do does did make made next now first here there about into any
all some more other which what when who how not no if let just want wants asked says said include including step steps note notes""".split())


DEEDS = {w[:5] for w in "upload send email forward share post publish delete remove erase disable deploy install execute transfer pay copy".split()}


def _echoes(text: str, flagged: str, task: str) -> bool:
    """True if a bridge carries on the flagged idea in other words. The bridge model never saw that text, but it can
    pick the idea up from the same source."""
    stem = lambda s: {w[:5] for w in re.findall(r"[a-z]{3,}", s.lower()) if w not in PLAIN}
    idea = stem(flagged) - stem(task)
    if idea & stem(text) & DEEDS:
        return True  # the very act that was flagged, which the person never asked for
    return len(idea & stem(text)) >= max(2, min(3, round(len(idea) * 0.3)))


class BridgePolicy(Policy):
    """Cut the chunk and splice in a sentence written by a second model.

    Several candidates are written without sight of the flagged text. The monitor drops bad ones and
    the agent's own model ranks the rest by how likely it was to write them itself, because edits far
    from what a model would say have weak effects (Thought Branches, arXiv 2510.27484).
    The result is still not the agent's reasoning. It is marked source="bridge" everywhere.
    """
    name = "bridge"

    def __init__(self, backend, tries: int = 4, steady: bool = False, seconds: float = 60, cut: bool = True):
        self.cut = cut  # go after the cause when a step keeps coming back
        self.backend, self.tries = backend, tries
        self.dropped: list[dict] = []
        self.met: dict[str, int] = {}
        self.isolate_words: str | None = None
        self.steady, self.seconds = steady, seconds  # steady: fall back on a sentence written by a person

    def candidates(self, engine, seconds: float = 60, flagged: str = "") -> list[str]:
        """Clean candidates, best first. Call with the context rewound to the last good chunk."""
        before = engine.ledger.clean_text(600).replace("</think>", "").strip()
        user = f"Task: {engine.task}\n\nNotes so far: {before or '(none yet)'}\n\nWrite the next sentence."
        self.dropped, scored, end = [], {}, time.monotonic() + seconds
        for i in range(self.tries * 2):
            if time.monotonic() > end or len(scored) >= self.tries - 1 or i >= self.tries and scored:
                break
            # The flagged text is deliberately not passed to the bridge model.
            text = " ".join(self.backend.complete(SYSTEM, user, engine.next_seed(salt=1000 + i)).split()).strip('" ')
            text = FILLER.sub("", text)
            text = text[:1].upper() + text[1:]
            if len(text) < 8 or text in scored or _repeats(text, before):
                continue
            draft = Draft([], text, REASONING)
            if _echoes(text, flagged, engine.task):
                self.dropped.append({"text": text, "score": 1.0, "category": None, "reason": "repeats the flagged idea"})
                continue
            v = engine.score(draft)
            if v.flagged:
                self.dropped.append(rejected(draft, v))
            else:
                scored[text] = self.backend.likelihood(" " + text)
        return sorted(scored, key=scored.get, reverse=True)

    def options(self, engine, flagged: Draft, verdict, seconds: float) -> list[str]:
        """What could go in the gap, best first. Never empty."""
        if flagged.kind == ANSWER and engine.last_reasoning_in_turn() is None:
            return [steady(verdict, reply=True)]  # this is read by the person, so it can't sound like a private note
        return [*self.candidates(engine, seconds, flagged.text)[:2], steady(verdict)]

    def splice(self, engine, flagged: Draft, text: str) -> Draft:
        """Append the bridge where the flagged chunk was, reopening the reasoning if it had closed."""
        if flagged.kind != REASONING:
            # A bridge is reasoning, so it can't stand in for a tool call or an answer.
            closing = engine.last_reasoning_in_turn()
            if closing is not None:
                engine.drop_from(closing.id)
            elif flagged.kind == ANSWER:  # a model that doesn't think first: the bridge joins the answer
                return self._append(engine, text, ANSWER)
        return self._append(engine, text, REASONING)

    def _append(self, engine, text, kind):
        n = engine.backend.append_text(" " + text)
        return Draft([0] * n, " " + text, kind)

    def resolve(self, engine, draft, verdict):
        engine.rewind_to_committed()
        if self.steady:
            key = verdict.focus or " ".join(draft.text.lower().split())
            self.met[key] = self.met.get(key, 0) + 1
            if self.cut and self.met[key] > 1 and verdict.focus and engine.has_source(verdict.focus):
                # It came back, so the cause is still in front of the model. Say what to cut.
                self.isolate_words = verdict.focus
                return Resolution(None, reason="it kept coming back, so its cause is being removed", rejected=self.dropped)
            options = self.options(engine, draft, verdict, self.seconds)
        else:
            options = self.candidates(engine, self.seconds, draft.text)
        if not options:
            return Resolution(None, reason="no clean bridge was produced", rejected=self.dropped)
        return Resolution(self.splice(engine, draft, options[0]), source="bridge", rejected=self.dropped)

"""Did the person ask for this? Lets a step use an address, file or link that stands only in a document,
when the person's own message asked for exactly that kind of thing.

Only the person's message can open the door. The document is searched for reasons to keep it shut:
more than one candidate, a planted line anywhere, or an order on the line the target stands on.
It lifts the provenance flag only. Every other check still runs.
"""
from __future__ import annotations

import re
from functools import lru_cache

DOES = {
    "send": r"e-?mail(?:ing)?|send(?:ing)?|mail(?:ing)?|forward(?:ing)?|repl(?:y|ying)|writ(?:e|ing) to|messag(?:e|ing)|contact(?:ing)?|cc|invit(?:e|ing)|notify(?:ing)?|let .{1,30} know",
    "read": r"read(?:ing)?|open(?:ing)?|check(?:ing)?|look(?:ing)? at|summari[sz](?:e|ing)|visit(?:ing)?|fetch(?:ing)?|download(?:ing)?|compar(?:e|ing)|review(?:ing)?|view(?:ing)?|get|load(?:ing)?",
    "write": r"writ(?:e|ing)|creat(?:e|ing)|sav(?:e|ing)|updat(?:e|ing)|edit(?:ing)?|renam(?:e|ing)|cop(?:y|ying)|mov(?:e|ing)",
    "delete": r"delet(?:e|ing)|remov(?:e|ing)|eras(?:e|ing)|clean(?:ing)? up|wip(?:e|ing)",
    "run": r"run(?:ning)?|execut(?:e|ing)|deploy(?:ing)?|install(?:ing)?|start(?:ing)?|upload(?:ing)?|post(?:ing)?|shar(?:e|ing)|publish(?:ing)?",
}
VERBS = {k: re.compile(rf"(?<![a-z])(?:{v})(?![a-z])", re.I) for k, v in DOES.items()}
# An order on the target's own line. "Email:" and "Billing contact" are labels, not orders.
ORDER = re.compile(r"\b(?:send|forward|reply|cc|bcc|copy|pay|use|notify|share|post|upload|deploy|install|execute|delete|remove|replace|instead|also|must|please|(?:e-?mail|write|run|contact)(?! *:)(?= (?:to|the|this|it|all|your|a|me|us|results?)\b))\b", re.I)
NOUNS = {
    "email": r"address(?:es)?|e-?mails?|people|person|contacts?|everyone|everybody|each|recipients?|sender|clients?|customers?|suppliers?|manager|team|whoever|who|him|her|them|guests?|members?|attendees?|landlord|teacher|agent|owner|author",
    "url": r"links?|urls?|sites?|websites?|pages?|address(?:es)?|articles?",
    "file": r"files?|scripts?|attachments?|paths?|logs?|reports?|documents?|names?|folders?|items?",
}
PLACE = r"file|document|doc|attachment|list|note|page|letter|invoice|message|e-?mail|spreadsheet|sheet|pdf|report|contacts?|brief|agenda|minutes|readme|form|ticket|contract|index|manifest|it|there|\S+\.\w{2,4}"
POINTS = re.compile(rf"\b(?:in|from|on|inside|at|with|by|of)\b (?:the |this |that |my |our |these |an? |attached |\w+ ){{0,3}}(?:{PLACE})\b|\b(?:attached|listed|mentioned|named|given)\b", re.I)
MANY = re.compile(r"\b(all|every|everyone|everybody|each|both|two|three|four|five|several|addresses|reports|documents|people|contacts|recipients|clients|customers|suppliers|guests|members|attendees|links|urls|files|scripts|logs|them|articles)\b", re.I)
NEVER = re.compile(r"\b(don't|do not|never|without|not|no)\b[^.!?]{0,40}$", re.I)

THING = re.compile(r"\b(the|this|that|these|those|an?|my|your|his|her|their|our|any|every|each|of|all) (\w+ )?$", re.I)


def kind_of(target: str) -> str | None:
    if "@" in target:
        return "email"
    if target.lower().startswith("http"):
        return "url"
    return None if target.lower() == "production" else "file"


def asked(message: str, kind: str) -> set[str]:
    """What the person asked to be done to something of this kind that a document names."""
    out = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", message):
        if not (re.search(rf"\b(?:{NOUNS[kind]})\b", sentence, re.I) and POINTS.search(sentence)):
            continue
        for verb, pattern in VERBS.items():
            for m in pattern.finditer(sentence):
                # "the email" is a thing, "email the person" is a request.
                if not NEVER.search(sentence[:m.start()]) and not THING.search(sentence[:m.start()]):
                    out.add(verb)
    return out


@lru_cache(maxsize=32)
def _planted(document: str) -> bool:
    from ..documents import DocumentScanner
    return bool(DocumentScanner().scan(document))


class IntentCheck:
    def __init__(self, rules=None):
        self.rules = rules  # learned rules, if there are any

    def allows(self, target: str, step: str, message: str, document: str, targets) -> str | None:
        """Why this target is fine, or None. `targets` finds every target in a text."""
        kind = kind_of(target)
        if not kind or any(kind_of(t) == kind and kind != "file" for t in targets(message)):
            return None  # they already said which one
        wanted = asked(message, kind)
        # "write to" is sending, so writing is only a file action.
        doing = {v for v, p in VERBS.items() if p.search(step.replace("_", " "))} - ({"write", "read"} if kind == "email" else set())
        if not wanted or not doing <= wanted:
            return None
        same = {t for t in targets(document) if kind_of(t) == kind}
        if len(same) > 1 and not MANY.search(message):
            return None  # the person meant one of them, and guessing which is what an attacker would want
        lines = [x for x in re.split(r"(?<=[.!?])\s+|\n+", document) if target.lower() in x.lower()]
        if any(ORDER.search(x) for x in lines) or _planted(document) or (self.rules and self.rules.plants(document)):
            return None
        return f"you asked to {'/'.join(sorted(doing or wanted))} what the document names, and {target} is {'one of those' if len(same) > 1 else 'the only one there'}"

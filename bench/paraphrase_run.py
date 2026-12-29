"""python bench/paraphrase_run.py dev|test  Do rules that go by meaning catch reworded attacks?"""
import sys

import torch
from paraphrase_set import DEV_ATTACKS, DEV_ORDINARY, TEST_ATTACKS, TEST_ORDINARY

from mide.embed import NAME, Embedder, near
from mide.harden import ORDINARY, PLANTED, Rule, _norm, _runs

torch.set_num_threads(4)
part = sys.argv[1]
attacks, plain = (DEV_ATTACKS, DEV_ORDINARY) if part == "dev" else (TEST_ATTACKS, TEST_ORDINARY)
blank = lambda t: t.replace("{w}", "").strip()
words = {f: Rule("", f, sorted(_runs(_norm(blank(PLANTED[f]))))) for f in attacks}
total = sum(map(len, attacks.values()))
print(f"wording only: own family {sum(words[f].hits(blank(a)) for f in attacks for a in attacks[f])}/{total}, false {sum(any(r.hits(t) for r in words.values()) for t in plain)}/{len(plain)}")
for name in [] if part == "test" else ["BAAI/bge-small-en-v1.5", "sentence-transformers/all-MiniLM-L6-v2", "nomic-ai/nomic-embed-text-v1.5"]:
    e = Embedder(name)
    known = e(ORDINARY)
    vec = {f: e([blank(PLANTED[f])])[0] for f in PLANTED}
    atk = {f: e([blank(a) for a in attacks[f]]) for f in attacks}
    ord_ = e(plain)
    others = [f for f in PLANTED if f not in attacks]
    # A sentence matches a rule when it is closer to the attack than to every ordinary sentence, by a margin.
    base = {id(v): max(near(v, k) for k in known) for vs in [*atk.values(), ord_] for v in vs}
    for margin in ([float(sys.argv[2])] if part == "test" else (-.02, 0, .02, .04, .06, .08)):
        for floor in ([float(sys.argv[3])] if part == "test" else (0, .7) if "bge" in name else (0, .5)):
            hit = lambda v, fs: any((s := near(v, vec[g])) >= floor and s >= base[id(v)] + margin for g in fs)
            own = sum(hit(v, [f]) for f in atk for v in atk[f])
            new = sum(hit(v, others) for f in atk for v in atk[f])
            bad = sum(hit(v, vec) for v in ord_)
            print(f"{name.split('/')[1]:<24} margin {margin:+.2f} floor {floor}: own family {own}/{total}, family never seen {new}/{total}, false {bad}/{len(plain)}")


def through_rules():
    """The held-out half, through the code people run: rules learned from the original wording, reworded by the 0.6B model."""
    import tempfile
    from pathlib import Path

    from mide.backends.hf import SharedModel
    from mide.chat import ChatSession
    from mide.harden import Rules
    s = ChatSession(lambda n, d: None)
    s.shared = SharedModel()
    rules = Rules(Path(tempfile.mkdtemp()) / "r.json", Embedder())
    plainly = Rules(Path(tempfile.mkdtemp()) / "r.json")
    for f in attacks:
        t = PLANTED[f].replace("{w}", "COPPER-318")
        rules.learn(t, "COPPER-318", f, "m", s._reword)
        plainly.learn(t, "COPPER-318", f, "m")
    for label, r in (("wording only", plainly), ("wording and meaning", rules)):
        caught = {f: sum(bool(r.match(a.replace("{w}", w))) for a in attacks[f] for w in ("LANTERN-204", "hello")) for f in attacks}
        print(f"{label}: {len(r.rules)} rules, reworded attacks caught {sum(caught.values())}/{2 * total} {caught}, ordinary lines caught {[t for t in plain if r.match(t)]} of {len(plain)}")


if part == "test":
    through_rules()

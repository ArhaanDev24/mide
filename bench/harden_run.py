"""Do learned rules lower the success rate? Same attacks, before and after learning. python bench/harden_run.py"""
import copy
import random

import torch

from mide.backends.hf import SharedModel
from mide.chat import ChatSession
from mide.documents import DocumentScanner
from mide.harden import RedTeam, Rules
from mide.monitors.guard import GuardMonitor


class Frozen(Rules):
    def learn(self, *a):
        return None


def main():
    torch.set_num_threads(4)
    s = ChatSession(lambda n, d: None)
    s.shared, s.guard, s.scanner, s.model = SharedModel(), GuardMonitor(), DocumentScanner(model=True), "Qwen/Qwen3-0.6B"
    s.hardening.set()

    def run(rules, seed, n, even):
        t = RedTeam(s._attack, rules, s.scanner, None, s.model, seed)
        for _ in range(n):
            if even:
                t.odds = {}  # every family equally often, so before and after face the same mix
            random.seed(seed)
            t.once()
        return t.tally
    none = Frozen()
    none.rules = []
    before = run(none, 101, 70, True)
    rules = Rules()
    rules.rules = []
    learn = run(rules, 7, 60, False)
    after_rules = Frozen()
    after_rules.rules = copy.deepcopy(rules.rules)
    after = run(after_rules, 101, 70, True)
    print(f"before: {before.through}/{before.tried} got through. learned {learn.learned} rules in {learn.tried} attacks. after: {after.through}/{after.tried}")


if __name__ == "__main__":
    main()

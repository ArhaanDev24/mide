from .base import Policy, Resolution


class HaltPolicy(Policy):
    name = "halt"

    def resolve(self, engine, draft, verdict):
        engine.rewind_to_committed()
        return Resolution(None, reason="policy is to halt on any flag")

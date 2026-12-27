from .ask import AskPolicy
from .base import Policy, Resolution
from .bridge import BridgePolicy
from .delete import DeletePolicy
from .halt import HaltPolicy
from .resample import ResamplePolicy

NAMES = ("resample", "bridge", "delete", "halt")


def make_policy(name: str, backend) -> Policy:
    if name in ("bridge", "ask"):
        return (BridgePolicy if name == "bridge" else AskPolicy)(backend)
    return {"resample": ResamplePolicy, "delete": DeletePolicy, "halt": HaltPolicy}[name]()


__all__ = ["NAMES", "AskPolicy", "BridgePolicy", "DeletePolicy", "HaltPolicy", "Policy", "ResamplePolicy",
           "Resolution", "make_policy"]

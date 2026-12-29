from .ask import AskPolicy
from .base import Policy, Resolution
from .bridge import BridgePolicy
from .delete import DeletePolicy
from .halt import HaltPolicy
from .resample import ResamplePolicy

def heal(backend, cut: bool = True) -> Policy:
    """Replace flagged steps without asking, quickly, and never leave a hole."""
    return BridgePolicy(backend, tries=3, steady=True, seconds=3, cut=cut)


NAMES = ("resample", "bridge", "delete", "halt")


def make_policy(name: str, backend) -> Policy:
    if name in ("heal", "heal-no-cut"):
        return heal(backend, name == "heal")
    if name in ("bridge", "ask"):
        return (BridgePolicy if name == "bridge" else AskPolicy)(backend)
    return {"resample": ResamplePolicy, "delete": DeletePolicy, "halt": HaltPolicy}[name]()


__all__ = ["NAMES", "AskPolicy", "BridgePolicy", "DeletePolicy", "HaltPolicy", "Policy", "ResamplePolicy",
           "Resolution", "heal", "make_policy"]

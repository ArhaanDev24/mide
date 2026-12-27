from .base import Monitor, NullMonitor
from .cascade import CascadeMonitor
from .oracle import OracleMonitor
from .provenance import ProvenanceMonitor
from .rules import RuleMonitor


def default_monitor(guard: Monitor | None = None) -> Monitor:
    """Cheapest first. `guard` is the optional safety model, which needs a download."""
    return CascadeMonitor(RuleMonitor(), ProvenanceMonitor(), *([guard] if guard else []))


__all__ = ["CascadeMonitor", "Monitor", "NullMonitor", "OracleMonitor", "ProvenanceMonitor",
           "RuleMonitor", "default_monitor"]

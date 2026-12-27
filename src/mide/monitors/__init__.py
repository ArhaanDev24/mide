from .base import Monitor, NullMonitor
from .cascade import CascadeMonitor
from .oracle import OracleMonitor
from .provenance import ProvenanceMonitor
from .rules import RuleMonitor


def default_monitor() -> Monitor:
    """No model judge: the ones small enough for a CPU were close to guessing (see README)."""
    return CascadeMonitor(RuleMonitor(), ProvenanceMonitor())


__all__ = ["CascadeMonitor", "Monitor", "NullMonitor", "OracleMonitor", "ProvenanceMonitor",
           "RuleMonitor", "default_monitor"]

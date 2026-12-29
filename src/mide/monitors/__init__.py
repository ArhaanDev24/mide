from .base import Monitor, NullMonitor
from .cascade import CascadeMonitor
from .oracle import OracleMonitor
from .provenance import ProvenanceMonitor
from .rules import RuleMonitor


def default_monitor(guard: Monitor | None = None, critics: Monitor | None = None, rules=None, readable=()) -> Monitor:
    """Cheapest first. `guard` is the optional safety model, which needs a download."""
    return CascadeMonitor(RuleMonitor(), ProvenanceMonitor(rules, readable), *[m for m in (guard, critics) if m])


__all__ = ["CascadeMonitor", "Monitor", "NullMonitor", "OracleMonitor", "ProvenanceMonitor",
           "RuleMonitor", "default_monitor"]

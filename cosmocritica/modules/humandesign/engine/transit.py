"""Current-sky (transit) activations."""

from __future__ import annotations

from datetime import datetime

from cosmocritica.astro.provider import EphemerisProvider, NodeMode

from .analysis import topology_dict
from .graph import analyze_topology
from .positions import activations_at


def analyze_transit(provider: EphemerisProvider, when_utc: datetime) -> dict:
    acts = activations_at(provider, provider.to_tt(when_utc), NodeMode.TRUE)
    active: dict[int, set[str]] = {}
    for act in acts.values():
        active.setdefault(act.gate, set()).add("t")
    topo = analyze_topology(active)
    return {
        "at_utc": when_utc.isoformat(),
        "activations": {body: act.to_dict() for body, act in acts.items()},
        **topology_dict(topo),
    }

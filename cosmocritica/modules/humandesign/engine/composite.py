"""Connection (two-person composite) analysis."""

from __future__ import annotations

from collections.abc import Mapping

from .analysis import determine_type, topology_dict
from .graph import analyze_topology, channel_index

ELECTROMAGNETIC = "electromagnetic"
COMPANIONSHIP = "companionship"
DOMINANCE = "dominance"
COMPROMISE = "compromise"


def classify_channel(a_gates: set[int], b_gates: set[int], gates: tuple[int, int]) -> dict | None:
    """Classify one channel for persons A and B, or None if the pair doesn't define it."""
    x, y = gates
    a_full = x in a_gates and y in a_gates
    b_full = x in b_gates and y in b_gates
    if a_full and b_full:
        return {"kind": COMPANIONSHIP, "holder": None}
    if a_full or b_full:
        holder, other = ("A", b_gates) if a_full else ("B", a_gates)
        has = [g for g in gates if g in other]
        return {"kind": DOMINANCE if not has else COMPROMISE, "holder": holder, "other_gates": has}
    union = a_gates | b_gates
    if x in union and y in union:
        return {"kind": ELECTROMAGNETIC, "holder": None}
    return None


def analyze_composite(a_active: Mapping[int, frozenset[str]], b_active: Mapping[int, frozenset[str]]) -> dict:
    """``a_active`` / ``b_active`` are each person's ``{gate: {"p","d"}}`` maps."""
    a_gates, b_gates = set(a_active), set(b_active)
    connections = []
    for ch in channel_index():
        result = classify_channel(a_gates, b_gates, ch.gates)
        if result:
            connections.append({"channel": ch.key, "gates": list(ch.gates), **result})

    merged: dict[int, set[str]] = {}
    for label, active in (("A", a_active), ("B", b_active)):
        for gate, sources in active.items():
            merged.setdefault(gate, set()).update(f"{label}:{s}" for s in sources)
    topo = analyze_topology(merged)
    defined = len(topo.defined_centers)

    counts = dict.fromkeys((ELECTROMAGNETIC, COMPANIONSHIP, DOMINANCE, COMPROMISE), 0)
    for c in connections:
        counts[c["kind"]] += 1

    return {
        "connections": connections,
        "counts": counts,
        "composite_type": determine_type(topo),
        "connection_theme": f"{defined}-{9 - defined}",
        **topology_dict(topo),
    }

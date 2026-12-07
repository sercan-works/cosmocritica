"""Fixed sample states (no ephemeris needed): theme preview, dev page, docs."""

from __future__ import annotations

from functools import cache

from ..engine.analysis import topology_dict
from ..engine.graph import analyze_topology
from .state import state_from_topology

PERSONAL = {
    34: "dp", 20: "p", 59: "d", 6: "p", 1: "d", 8: "p", 64: "p", 47: "d", 17: "p", 43: "d",
    25: "p", 51: "d", 28: "d", 38: "p", 13: "p", 41: "d", 57: "p", 3: "d", 9: "p", 44: "p",
    36: "d", 12: "p", 62: "d",
}  # fmt: skip
PARTNER = {
    10: "dp", 57: "d", 2: "p", 14: "d", 29: "p", 46: "d", 21: "p", 45: "d", 32: "p", 54: "d",
    19: "p", 49: "d", 39: "p", 55: "p", 61: "d", 24: "p", 11: "d", 56: "p",
}  # fmt: skip
TRANSIT = dict.fromkeys((41, 19, 13, 33, 49, 4, 7, 27, 50, 63, 30, 56, 2), "t")


def _state(active: dict[int, set[str]]) -> dict:
    return state_from_topology(topology_dict(analyze_topology(active)))


@cache
def personal_state() -> dict:
    return _state({g: set(s) for g, s in PERSONAL.items()})


@cache
def composite_state() -> dict:
    merged: dict[int, set[str]] = {}
    for who, chart in (("A", PERSONAL), ("B", PARTNER)):
        for g, sides in chart.items():
            merged.setdefault(g, set()).update(f"{who}:{s}" for s in sides)
    return _state(merged)


@cache
def transit_state() -> dict:
    return _state({g: set(s) for g, s in TRANSIT.items()})

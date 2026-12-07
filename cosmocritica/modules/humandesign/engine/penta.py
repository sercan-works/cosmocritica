"""Penta (3–5 people) analysis over the six G–Throat–Sacral channels."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .data import penta as P


class PentaSizeError(ValueError):
    pass


def analyze_penta(members: Sequence[Mapping[int, frozenset[str]]]) -> dict:
    """``members`` holds each person's ``{gate: {"p","d"}}`` map, in member order."""
    if not P.MIN_MEMBERS <= len(members) <= P.MAX_MEMBERS:
        raise PentaSizeError(f"A penta needs {P.MIN_MEMBERS}–{P.MAX_MEMBERS} members, got {len(members)}.")

    contributors: dict[int, list[int]] = {
        gate: [i for i, active in enumerate(members) if gate in active] for gate in P.GATES
    }
    channels = []
    for a, b in P.CHANNELS:
        defined = bool(contributors[a]) and bool(contributors[b])
        single_holders = [i for i, active in enumerate(members) if a in active and b in active]
        channels.append(
            {
                "channel": f"{a}-{b}",
                "gates": [a, b],
                "zone": "upper" if (a, b) in P.UPPER_CHANNELS else "lower",
                "defined": defined,
                "held_by_one": single_holders,  # members carrying the whole channel alone
            }
        )
    gaps = [g for g in P.GATES if not contributors[g]]
    defined_count = sum(1 for c in channels if c["defined"])
    return {
        "members": len(members),
        "gates": {str(g): contributors[g] for g in P.GATES},
        "channels": channels,
        "gaps": gaps,
        "defined_channels": defined_count,
        "upper_complete": all(c["defined"] for c in channels if c["zone"] == "upper"),
        "lower_complete": all(c["defined"] for c in channels if c["zone"] == "lower"),
    }

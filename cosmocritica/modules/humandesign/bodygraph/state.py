"""Engine output → the compact state the bodygraph (server SVG and TS ``applyState``) consumes.

``{"gates": {"34": ["d", "p"]}, "centers": {"sacral": "defined", …}, "channels": ["20-34"]}``

Source labels become colour tokens: ``p``/``d`` (personality/design), ``t`` (transit),
``m1``…``m5`` (people in a composite or penta). At most two tokens are drawn per
element: the first fills, the second shows as a stripe/ring.
"""

from __future__ import annotations

TOKEN_ORDER = ("d", "p", "t", "m1", "m2", "m3", "m4", "m5")
MEMBER_TOKENS = {"A": "m1", "B": "m2", **{f"m{i}": f"m{i + 1}" for i in range(5)}}
CENTER_STATES = ("defined", "undefined", "open")


def tokens_for(sources) -> list[str]:
    tokens: set[str] = set()
    for source in sources:
        who, sep, _side = str(source).partition(":")
        tokens.add(MEMBER_TOKENS.get(who, who) if sep else who)
    return sorted((t for t in tokens if t in TOKEN_ORDER), key=TOKEN_ORDER.index)


def state_from_topology(topology: dict) -> dict:
    """Accepts the ``topology_dict`` part of any engine result (personal, composite, transit)."""
    return {
        "gates": {str(g): tokens_for(srcs) for g, srcs in topology.get("gates", {}).items()},
        "centers": {c: s for c, s in topology.get("centers", {}).items() if s in CENTER_STATES},
        "channels": [c["key"] if isinstance(c, dict) else str(c) for c in topology.get("channels", [])],
    }


def empty_state() -> dict:
    return {"gates": {}, "centers": {}, "channels": []}

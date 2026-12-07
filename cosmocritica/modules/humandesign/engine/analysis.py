"""Derived Human Design attributes: type, authority, profile, cross, variables…"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cache

from .activation import Activation
from .data import types as T
from .data.centers import HEART, MENTAL_CENTERS, MOTORS, SACRAL, SOLAR_PLEXUS, SPLEEN, THROAT, G
from .data.crosses import CROSSES, CrossRow
from .data.variables import (
    COGNITION,
    DETERMINATION,
    ENVIRONMENT,
    MOTIVATION,
    ORIENTATION_NAMES,
    PERSPECTIVE,
    SENSE,
    VARIABLE_SOURCES,
)
from .graph import Topology, analyze_topology


def determine_type(topo: Topology) -> str:
    if not topo.defined_centers:
        return T.REFLECTOR
    if SACRAL in topo.defined_centers:
        return T.MANIFESTING_GENERATOR if topo.motor_to_throat else T.GENERATOR
    return T.MANIFESTOR if topo.motor_to_throat else T.PROJECTOR


def determine_authority(topo: Topology) -> str:
    defined = topo.defined_centers
    if not defined:
        return T.LUNAR
    if SOLAR_PLEXUS in defined:
        return T.EMOTIONAL
    if SACRAL in defined:
        return T.SACRAL
    if SPLEEN in defined:
        return T.SPLENIC
    if HEART in defined:
        return T.EGO_MANIFESTED if topo.connected(HEART, THROAT) else T.EGO_PROJECTED
    if G in defined:
        return T.SELF_PROJECTED
    return T.MENTAL


def projector_kind(topo: Topology) -> str | None:
    if determine_type(topo) != T.PROJECTOR:
        return None
    defined = topo.defined_centers
    if defined <= MENTAL_CENTERS:
        return "mental"
    if defined & MOTORS:
        return "energy"
    return "classic"


def profile_of(p_sun: Activation, d_sun: Activation) -> tuple[int, int]:
    profile = (p_sun.line, d_sun.line)
    if profile not in T.PROFILES:  # impossible with a correct 88° design arc
        raise ValueError(f"Invalid profile {profile[0]}/{profile[1]}")
    return profile


@cache
def cross_table() -> dict[tuple[int, str], CrossRow]:
    return {(row.p_sun, row.angle): row for row in CROSSES}


def cross_family(title_en: str) -> tuple[str, int | None]:
    """'The Sphinx 4' → ('The Sphinx', 4); 'Self Expression' → ('Self Expression', None)."""
    head, _, tail = title_en.rpartition(" ")
    return (head, int(tail)) if tail.isdigit() and head else (title_en, None)


@dataclass(frozen=True, slots=True)
class CrossResult:
    angle: str
    p_sun: int
    p_earth: int
    d_sun: int
    d_earth: int
    title_en: str
    family_en: str
    number: int | None
    consistent: bool  # the table's design gates match the chart's actual design gates

    @property
    def key(self) -> str:
        return f"{self.angle}-{self.p_sun}"

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "angle": self.angle,
            "gates": [self.p_sun, self.p_earth, self.d_sun, self.d_earth],
            "title_en": self.title_en,
            "family_en": self.family_en,
            "number": self.number,
            "consistent": self.consistent,
        }


def incarnation_cross(personality: dict[str, Activation], design: dict[str, Activation]) -> CrossResult:
    p_sun, d_sun = personality["sun"], design["sun"]
    angle, _group = T.PROFILES[profile_of(p_sun, d_sun)]
    row = cross_table()[(p_sun.gate, angle)]
    family, number = cross_family(row.title_en)
    consistent = (row.p_earth, row.d_sun, row.d_earth) == (
        personality["earth"].gate,
        d_sun.gate,
        design["earth"].gate,
    )
    return CrossResult(
        row.angle, row.p_sun, row.p_earth, row.d_sun, row.d_earth, row.title_en, family, number, consistent
    )


def _orientation(tone: int) -> str:
    return "left" if tone <= 3 else "right"


def variables_of(personality: dict[str, Activation], design: dict[str, Activation]) -> dict:
    sides = {"personality": personality, "design": design}
    out: dict[str, dict] = {}
    for variable, (side, body, _row) in VARIABLE_SOURCES.items():
        act = sides[side][body]
        orientation = _orientation(act.tone)
        entry = {
            "color": act.color,
            "tone": act.tone,
            "base": act.base,
            "orientation": orientation,
            "orientation_name": ORIENTATION_NAMES[variable][0 if orientation == "left" else 1],
        }
        if variable == "determination":
            kind, left, right = DETERMINATION[act.color]
            entry |= {"kind": kind, "variant": left if orientation == "left" else right}
        elif variable == "environment":
            kind, left, right = ENVIRONMENT[act.color]
            entry |= {"kind": kind, "variant": left if orientation == "left" else right}
        elif variable == "motivation":
            entry["kind"] = MOTIVATION[act.color]
        else:
            entry["kind"] = PERSPECTIVE[act.color]
        out[variable] = entry

    arrows = {k: out[k]["orientation"][0].upper() for k in out}
    out["notation"] = (
        f"P{arrows['motivation']}{arrows['perspective']} D{arrows['determination']}{arrows['environment']}"
    )
    out["cognition"] = COGNITION[design["sun"].tone]
    out["sense"] = SENSE[personality["sun"].tone]
    return out


def active_from_imprint(personality: dict[str, Activation], design: dict[str, Activation]):
    active: dict[int, set[str]] = {}
    for label, acts in (("p", personality), ("d", design)):
        for act in acts.values():
            active.setdefault(act.gate, set()).add(label)
    return {g: frozenset(s) for g, s in active.items()}


def circuitry(topo: Topology) -> dict[str, int]:
    counts = Counter(ch.circuit_group for ch in topo.defined_channels)
    return {group: counts.get(group, 0) for group in ("individual", "collective", "tribal", "integration")}


def topology_dict(topo: Topology) -> dict:
    return {
        "centers": topo.center_states,
        "channels": [
            {
                "key": ch.key,
                "gates": list(ch.gates),
                "centers": list(ch.centers),
                "type": ch.channel_type,
                "circuit": ch.circuit,
                "group": ch.circuit_group,
                "sources": {str(g): sorted(topo.active[g]) for g in ch.gates},
            }
            for ch in topo.defined_channels
        ],
        "gates": {str(g): sorted(s) for g, s in sorted(topo.active.items())},
        "hanging_gates": list(topo.hanging_gates),
        "definition": topo.definition,
        "split_kind": topo.split_kind,
        "bridge_gates": list(topo.bridge_gates),
        "components": [sorted(c) for c in topo.components],
    }


def analyze_personal(personality: dict[str, Activation], design: dict[str, Activation]) -> dict:
    topo = analyze_topology(active_from_imprint(personality, design))
    hd_type = determine_type(topo)
    authority = determine_authority(topo)
    p_line, d_line = profile_of(personality["sun"], design["sun"])
    angle, profile_group = T.PROFILES[(p_line, d_line)]
    strategy, signature, not_self = T.TYPE_TRAITS[hd_type]
    return {
        "type": hd_type,
        "projector_kind": projector_kind(topo),
        "strategy": strategy,
        "signature": signature,
        "not_self": not_self,
        "authority": authority,
        "profile": f"{p_line}/{d_line}",
        "profile_angle": angle,
        "profile_group": profile_group,
        "cross": incarnation_cross(personality, design).to_dict(),
        "variables": variables_of(personality, design),
        "circuitry": circuitry(topo),
        **topology_dict(topo),
    }


__all__ = [
    "analyze_personal",
    "determine_authority",
    "determine_type",
    "incarnation_cross",
    "projector_kind",
    "variables_of",
]

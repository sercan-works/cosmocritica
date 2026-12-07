"""Bodygraph topology: which channels/centres a set of active gates defines.

Everything here works on ``{gate: sources}`` where *sources* label who/what
activates the gate: ``{"p", "d"}`` for a personal chart, ``{"A:p", "B:d"}`` for a
composite, ``{"m0:p", …}`` for a penta, ``{"t"}`` for a transit. That keeps one
implementation for every chart kind and makes it testable with synthetic sets.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cache

from .data.centers import CENTERS, MOTORS, THROAT
from .data.channels import CHANNELS
from .data.gates import GATES

ActiveGates = Mapping[int, frozenset[str]]


@dataclass(frozen=True, slots=True)
class ChannelInfo:
    key: str
    gates: tuple[int, int]
    centers: tuple[str, str]
    channel_type: str
    circuit: str
    circuit_group: str
    name_en: str


@cache
def channel_index() -> tuple[ChannelInfo, ...]:
    return tuple(
        ChannelInfo(
            key=f"{row.gates[0]}-{row.gates[1]}",
            gates=row.gates,
            centers=(GATES[row.gates[0]].center, GATES[row.gates[1]].center),
            channel_type=row.channel_type,
            circuit=row.circuit,
            circuit_group=row.circuit_group,
            name_en=row.name_en,
        )
        for row in CHANNELS
    )


@cache
def channels_by_key() -> dict[str, ChannelInfo]:
    return {c.key: c for c in channel_index()}


@cache
def channels_of_gate() -> dict[int, tuple[ChannelInfo, ...]]:
    out: dict[int, list[ChannelInfo]] = {g: [] for g in GATES}
    for ch in channel_index():
        for g in ch.gates:
            out[g].append(ch)
    return {g: tuple(chs) for g, chs in out.items()}


def harmonic_gates(gate: int) -> tuple[int, ...]:
    """Gates that complete a channel with ``gate``."""
    return tuple(next(x for x in ch.gates if x != gate) for ch in channels_of_gate()[gate])


@dataclass(frozen=True)
class Topology:
    active: dict[int, frozenset[str]]
    defined_channels: tuple[ChannelInfo, ...]
    defined_centers: frozenset[str]
    components: tuple[frozenset[str], ...]
    center_states: dict[str, str]
    hanging_gates: tuple[int, ...]
    motor_to_throat: bool
    split_kind: str | None = None
    bridge_gates: tuple[int, ...] = field(default_factory=tuple)

    @property
    def definition(self) -> str:
        return ("none", "single", "split", "triple_split", "quadruple_split")[min(len(self.components), 4)]

    def component_of(self, center: str) -> frozenset[str] | None:
        return next((c for c in self.components if center in c), None)

    def connected(self, a: str, b: str) -> bool:
        comp = self.component_of(a)
        return comp is not None and b in comp


def normalize_active(active: Mapping[int, Iterable[str]]) -> dict[int, frozenset[str]]:
    out: dict[int, frozenset[str]] = {}
    for gate, sources in active.items():
        if gate not in GATES:
            raise ValueError(f"Unknown gate {gate}")
        srcs = frozenset(sources)
        if srcs:
            out[int(gate)] = srcs
    return out


def analyze_topology(active: Mapping[int, Iterable[str]]) -> Topology:
    act = normalize_active(active)
    defined = tuple(ch for ch in channel_index() if ch.gates[0] in act and ch.gates[1] in act)

    # Union-find over centres joined by defined channels.
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for ch in defined:
        for c in ch.centers:
            parent.setdefault(c, c)
        ra, rb = find(ch.centers[0]), find(ch.centers[1])
        if ra != rb:
            parent[ra] = rb

    groups: dict[str, set[str]] = {}
    for c in parent:
        groups.setdefault(find(c), set()).add(c)
    components = tuple(
        sorted((frozenset(g) for g in groups.values()), key=lambda s: min(CENTERS.index(c) for c in s))
    )
    defined_centers = frozenset(parent)

    states = {}
    for center in CENTERS:
        if center in defined_centers:
            states[center] = "defined"
        elif any(GATES[g].center == center for g in act):
            states[center] = "undefined"
        else:
            states[center] = "open"

    in_defined = {g for ch in defined for g in ch.gates}
    hanging = tuple(sorted(g for g in act if g not in in_defined))
    motor_to_throat = any(THROAT in comp and comp & MOTORS for comp in components)

    split_kind, bridges = None, ()
    if len(components) >= 2:
        bridges = _bridge_gates(act, components)
        if len(components) == 2:
            split_kind = "simple" if _min_bridge_cost(act, components) <= 1 else "wide"

    return Topology(
        active=act,
        defined_channels=defined,
        defined_centers=defined_centers,
        components=components,
        center_states=states,
        hanging_gates=hanging,
        motor_to_throat=motor_to_throat,
        split_kind=split_kind,
        bridge_gates=bridges,
    )


def _channel_cost(ch: ChannelInfo, act: Mapping[int, frozenset[str]]) -> int:
    return sum(1 for g in ch.gates if g not in act)


def _min_bridge_cost(act: Mapping[int, frozenset[str]], components: tuple[frozenset[str], ...]) -> int:
    """Fewest missing gates needed to join the two components (paths may cross undefined centres)."""
    source, target = components
    dist = {c: (0 if c in source else 10**9) for c in CENTERS}
    heap = [(0, c) for c in source]
    adjacency: dict[str, list[tuple[str, int]]] = {c: [] for c in CENTERS}
    for ch in channel_index():
        cost = _channel_cost(ch, act)
        a, b = ch.centers
        adjacency[a].append((b, cost))
        adjacency[b].append((a, cost))
    while heap:
        d, c = heapq.heappop(heap)
        if c in target:
            return d
        if d > dist[c]:
            continue
        for nxt, w in adjacency[c]:
            if d + w < dist[nxt]:
                dist[nxt] = d + w
                heapq.heappush(heap, (d + w, nxt))
    return 10**9


def _bridge_gates(
    act: Mapping[int, frozenset[str]], components: tuple[frozenset[str], ...]
) -> tuple[int, ...]:
    """Single missing gates that would complete a channel between two different components."""
    comp_of = {c: i for i, comp in enumerate(components) for c in comp}
    bridges = set()
    for ch in channel_index():
        if _channel_cost(ch, act) != 1:
            continue
        a, b = ch.centers
        if a in comp_of and b in comp_of and comp_of[a] != comp_of[b]:
            bridges.update(g for g in ch.gates if g not in act)
    return tuple(sorted(bridges))

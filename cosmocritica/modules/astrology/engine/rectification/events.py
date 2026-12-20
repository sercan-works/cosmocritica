"""Life events: what was moving across the angles when something important happened.

The classical way to rectify: an event (a marriage, a move, a loss) tends to come
when a slow planet crosses an angle, or when the angles, directed by solar arc, reach
a natal planet. Each technique turns the event's date into a few longitudes that do
not depend on the birth minute, and the minute decides where the angles were:

* **Transits:** where Jupiter (when the date is precise enough), Saturn, Uranus,
  Neptune and Pluto stood on the day, against the four angles.
* **Solar arc, angles:** the directed Ascendant and Midheaven (angle + arc) against
  the natal luminaries, Venus, Mars and Saturn, conjunction or opposition.
* **Solar arc, planets:** those planets directed (planet + arc) against the angles.
* **Progressed Moon:** the secondary-progressed Moon against the four angles.

The arc is the progressed Sun's distance from the natal Sun (a day after birth for
each year of life), so it barely depends on the birth minute; the progressed Moon's
shift is taken the same way and added to each slice's natal Moon.

A date known only to the month or year spreads every longitude over what it may have
been; a spread lowers a hit's peak (see :func:`~.family.closeness`) and points spread
wider than ``MAX_SPREAD`` are dropped. Each event has a *focus*: relationships the
Ascendant–Descendant axis, work and home the Midheaven–Imum Coeli axis; hits on the
other axis count half. A whole event is worth at most ``1 + EVENT_BOOST`` (2 : 1):
more than family echo, less than a dated memory of the birth itself. Whether any of
this works is for calibration to show.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

import numpy as np

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.provider import EphemerisProvider, NodeMode, normalize, wrap180

from ..data.signs import SIGNS
from .evidence import Evidence
from .family import MAX_SPREAD, Point, arc_span, closeness
from .grid import Grid


class EventKind(StrEnum):
    MARRIAGE = "marriage"
    SEPARATION = "separation"
    CHILD_BIRTH = "child_birth"
    MOVE = "move"
    GRADUATION = "graduation"
    CAREER_START = "career_start"
    PROMOTION = "promotion"
    JOB_LOSS = "job_loss"
    SUDDEN = "sudden"
    LOSS = "loss"
    # Family events.
    SIBLING_BIRTH = "sibling_birth"
    PARENTS_SEPARATION = "parents_separation"
    PARENT_LOSS = "parent_loss"
    GRANDPARENT_LOSS = "grandparent_loss"


class Axis(StrEnum):
    HORIZON = "asc"  # Ascendant–Descendant
    MERIDIAN = "mc"  # Midheaven–Imum Coeli


_BOTH = (Axis.HORIZON, Axis.MERIDIAN)
#: Which axis each kind of event is about (hits on the other axis count ``OFF_FOCUS``).
EVENT_FOCUS: Mapping[EventKind, tuple[Axis, ...]] = {
    EventKind.MARRIAGE: (Axis.HORIZON,),
    EventKind.SEPARATION: (Axis.HORIZON,),
    EventKind.CHILD_BIRTH: _BOTH,
    EventKind.MOVE: (Axis.MERIDIAN,),
    EventKind.GRADUATION: (Axis.MERIDIAN,),
    EventKind.CAREER_START: (Axis.MERIDIAN,),
    EventKind.PROMOTION: (Axis.MERIDIAN,),
    EventKind.JOB_LOSS: (Axis.MERIDIAN,),
    EventKind.SUDDEN: (Axis.HORIZON,),
    EventKind.LOSS: _BOTH,
    EventKind.SIBLING_BIRTH: _BOTH,
    EventKind.PARENTS_SEPARATION: (Axis.MERIDIAN,),
    EventKind.PARENT_LOSS: (Axis.MERIDIAN,),
    EventKind.GRANDPARENT_LOSS: (Axis.MERIDIAN,),
}
OFF_FOCUS = 0.5
#: A full hit multiplies a slice's odds by ``1 + EVENT_BOOST``.
EVENT_BOOST = 1.0

TRANSIT_BODIES: tuple[Body, ...] = (Body.JUPITER, Body.SATURN, Body.URANUS, Body.NEPTUNE, Body.PLUTO)
DIRECTED_BODIES: tuple[Body, ...] = (Body.SUN, Body.MOON, Body.VENUS, Body.MARS, Body.SATURN)
#: Orbs (degrees) of an exactly dated hit, by technique.
TRANSIT_ORB = 2.0
ARC_ORB = 1.0
PROGRESSED_MOON_ORB = 1.0
#: Technique weights inside one event.
TECHNIQUE_WEIGHT: Mapping[str, float] = {
    "transit": 1.0,
    "arc_angle": 0.8,
    "arc_planet": 0.8,
    "progressed_moon": 0.6,
}
#: Days per year of life in secondary progressions (the tropical year).
YEAR_DAYS = 365.2422
#: How many hits each event keeps in its report (strongest first).
REPORTED_HITS = 8
#: A hit "belongs" to the rising signs of the slices where it reaches this share of its peak.
STRONG_SHARE = 0.5


@dataclass(frozen=True)
class Timing:
    """What an event's date fixes, whatever the birth minute."""

    #: Transiting planets during the event (dropped when the date is too vague for them).
    transits: tuple[Point, ...]
    #: Solar arc (degrees) and its half-width over the event's dates.
    arc: float
    arc_spread: float
    #: Progressed Moon minus natal Moon (degrees), and its half-width.
    moon_shift: float
    moon_shift_spread: float


@dataclass(frozen=True)
class LifeEvent:
    key: str
    kind: EventKind
    timing: Timing

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("An event needs a key.")
        object.__setattr__(self, "kind", EventKind(self.kind))


def _progressed(birth_utc: datetime, when_utc: datetime) -> datetime:
    """The secondary-progressed instant for a moment of life: a day per year."""
    return birth_utc + timedelta(days=(when_utc - birth_utc).total_seconds() / 86400.0 / YEAR_DAYS)


def _samples(start_utc: datetime, end_utc: datetime) -> list[datetime]:
    days = (end_utc - start_utc).total_seconds() / 86400.0
    step = 1.0 if days <= 62 else 5.0
    count = max(2, math.ceil(days / step) + 1)
    return [start_utc + (end_utc - start_utc) * (i / (count - 1)) for i in range(count)]


def event_timing(
    provider: EphemerisProvider,
    birth_utc: datetime,
    start_utc: datetime,
    end_utc: datetime,
    *,
    node_mode: NodeMode = NodeMode.TRUE,
) -> Timing:
    """Transits, arc and progressed-Moon shift for an event somewhere in ``[start, end]``.

    ``birth_utc`` is any instant of the birth day (the arc moves about a minute of arc
    in a day of birth times); the event must come after it.
    """
    for t in (birth_utc, start_utc, end_utc):
        if t.tzinfo is None:
            raise ValueError("Times must be timezone-aware.")
    if end_utc < start_utc:
        raise ValueError("The event's dates must not end before they start.")
    if start_utc <= birth_utc:
        raise ValueError("The event must come after the birth.")
    moments = _samples(start_utc, end_utc)

    jds = np.array([provider.to_tt(t) for t in moments])
    lons = provider.longitudes(jds, TRANSIT_BODIES, node_mode=node_mode)
    transits = []
    for body in TRANSIT_BODIES:
        mid, half = arc_span(np.atleast_1d(lons[body]))
        if half <= MAX_SPREAD:
            transits.append(Point(body.value, mid, half))

    natal = provider.longitudes(provider.to_tt(birth_utc), (Body.SUN, Body.MOON), node_mode=node_mode)
    progressed_jds = np.array([provider.to_tt(_progressed(birth_utc, t)) for t in moments])
    progressed = provider.longitudes(progressed_jds, (Body.SUN, Body.MOON), node_mode=node_mode)
    arcs = normalize(np.atleast_1d(progressed[Body.SUN]) - float(natal[Body.SUN]))
    shifts = normalize(np.atleast_1d(progressed[Body.MOON]) - float(natal[Body.MOON]))
    arc, arc_spread = arc_span(arcs)
    shift, shift_spread = arc_span(shifts)
    return Timing(tuple(transits), arc, arc_spread, shift, shift_spread)


def _axis_distance(a: np.ndarray, b: np.ndarray | float) -> np.ndarray:
    """Distance from ``a`` to the nearer end of the axis through ``b`` (conjunction or opposition)."""
    d = np.abs(wrap180(np.asarray(a) - b))
    return np.minimum(d, 180.0 - d)


def event_evidence(event: LifeEvent, grid: Grid) -> Evidence:
    """Slices whose angles the event's transits and directions reach, favoured.

    Hits combine like independent chances (``1 − Π(1 − k)``). ``meta`` keeps the
    strongest hits with the rising signs they support, for the explanation.
    """
    if not grid.lons:
        raise ValueError("Life events need a grid with planet positions.")
    focus = EVENT_FOCUS[event.kind]
    timing = event.timing
    angles = {
        "asc": (grid.asc, Axis.HORIZON),
        "dsc": (normalize(grid.asc + 180.0), Axis.HORIZON),
        "mc": (grid.mc, Axis.MERIDIAN),
        "ic": (normalize(grid.mc + 180.0), Axis.MERIDIAN),
    }

    def weight(technique: str, axis: Axis) -> float:
        return TECHNIQUE_WEIGHT[technique] * (1.0 if axis in focus else OFF_FOCUS)

    hits: list[tuple[str, str, str, np.ndarray]] = []
    for point in timing.transits:
        for name, (lons, axis) in angles.items():
            k = closeness(np.abs(wrap180(lons - point.lon)), point.spread, TRANSIT_ORB)
            hits.append(("transit", point.name, name, weight("transit", axis) * k))
    for body in DIRECTED_BODIES:
        natal = grid.lons[body]
        for name in ("asc", "mc"):
            lons, axis = angles[name]
            k = closeness(_axis_distance(lons + timing.arc, natal), timing.arc_spread, ARC_ORB)
            hits.append(("arc_angle", body.value, name, weight("arc_angle", axis) * k))
        for name in ("asc", "mc"):
            lons, axis = angles[name]
            k = closeness(_axis_distance(natal + timing.arc, lons), timing.arc_spread, ARC_ORB)
            hits.append(("arc_planet", body.value, name, weight("arc_planet", axis) * k))
    moon = grid.lons[Body.MOON] + timing.moon_shift
    for name, (lons, axis) in angles.items():
        k = closeness(np.abs(wrap180(lons - moon)), timing.moon_shift_spread, PROGRESSED_MOON_ORB)
        hits.append(("progressed_moon", "moon", name, weight("progressed_moon", axis) * k))

    miss = np.ones(grid.n)
    reported = []
    for technique, body, target, k in hits:
        peak = float(k.max())
        if peak <= 0.0:
            continue
        miss *= 1.0 - k
        strong = grid.asc_sign[k >= STRONG_SHARE * peak]
        reported.append(
            {
                "technique": technique,
                "body": body,
                "target": target,
                "peak": round(peak, 3),
                "signs": sorted(set(strong.tolist()), key=SIGNS.index),
            }
        )
    reported.sort(key=lambda h: -h["peak"])
    loglik = np.log1p(EVENT_BOOST * (1.0 - miss))
    return Evidence(
        key=f"event:{event.key}",
        kind="event",
        loglik=loglik,
        meta={"event": event.kind.value, "hits": reported[:REPORTED_HITS]},
    )

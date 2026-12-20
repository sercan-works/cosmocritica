"""Daily transits for a calendar: the fast planets against a natal chart, day by day.

:func:`daily_sky` takes a run of days by their boundaries (the caller's local
midnights, in UTC, so a day is whatever the reader's calendar says) and returns:

* ``transits``: every window in which the Sun, Mercury, Venus or Mars makes a major
  aspect to a natal planet or angle, and the Moon a conjunction or opposition to the
  natal Sun, Moon or Ascendant (the Moon aspects everything within a month, so only
  these are read). Each window has its exact passes and, per day of the run, the
  closest it came that day (``days``: ``[[day index, orb], …]``);
* ``days``: per day, the Moon's and the Sun's sign and natal house at the day's midpoint;
* ``events``: moon phases, stations (Mercury → Pluto turning retrograde or direct), sign
  ingresses (the Moon's included) and the Moon and the Sun changing natal house.

:func:`day_scores` weighs each day's active transits into harmony and tension, the
same way the synastry scores are made (``compatibility``), and gives the day a tone.

Positions are sampled hourly; window edges, exact passes, phases and ingresses are
interpolated between samples, which keeps even the Moon within a minute or two. The
run is padded by ``PAD_DAYS`` on both sides so a window that began before the first
day still shows its real start. A natal Moon without a birth time is only known to
about ±7°, which would move a transit to it by days: it is then not a target.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.houses import house_of
from cosmocritica.astro.provider import EphemerisProvider, wrap180

from . import compatibility as C
from .data.aspects import ANGLES, ORB_FACTOR, TONE, TRANSIT_ASPECTS, AspectDef
from .data.signs import PLANETS, SIGNS
from .transits import _sides, _windows, natal_points

#: Transiting bodies read day by day.
FAST_BODIES: tuple[Body, ...] = (Body.SUN, Body.MOON, Body.MERCURY, Body.VENUS, Body.MARS)
#: Bodies whose stations and ingresses mark the calendar (the Sun and Moon never station).
SKY_BODIES: tuple[Body, ...] = (
    Body.SUN,
    Body.MOON,
    Body.MERCURY,
    Body.VENUS,
    Body.MARS,
    Body.JUPITER,
    Body.SATURN,
    Body.URANUS,
    Body.NEPTUNE,
    Body.PLUTO,
)
STATION_BODIES: tuple[Body, ...] = SKY_BODIES[2:]
#: Natal points the fast planets are read against.
TARGETS: tuple[str, ...] = (*(str(p) for p in PLANETS), *ANGLES)
#: The Moon passes every point within a month: only these contacts are read.
MOON_TARGETS: frozenset[str] = frozenset({"sun", "moon", "asc"})
MOON_ASPECTS: frozenset[str] = frozenset({"conjunction", "opposition"})
#: Bodies whose natal house is followed day by day.
HOUSE_BODIES: tuple[Body, ...] = (Body.SUN, Body.MOON)
PHASES: tuple[tuple[float, str], ...] = (
    (0.0, "new_moon"),
    (90.0, "first_quarter"),
    (180.0, "full_moon"),
    (270.0, "last_quarter"),
)
SAMPLES_PER_DAY = 24
PAD_DAYS = 30
#: Window of the slope used to find stations (hours): long enough to smooth nutation wobbles.
STATION_SPAN = SAMPLES_PER_DAY

# --- day scores ------------------------------------------------------------------------
#: How much a transiting body colours a day (the Moon's contacts last hours).
BODY_WEIGHT: dict[str, float] = {"sun": 1.0, "mars": 1.0, "venus": 0.9, "mercury": 0.8, "moon": 0.6}
#: How much the natal point it touches matters.
TARGET_WEIGHT: dict[str, float] = {
    **C.POINT_WEIGHT,
    "asc": 1.1,
    "mc": 1.0,
    "venus": 1.0,
    "mars": 1.0,
}
#: Harmony share of a conjunction with the MC (not a synastry point).
MC_EASE = 0.85
#: Day bands, set from 300 random charts over a month each (9,300 days): about 14 % of
#: days read quiet, 27 % flowing, 35 % mixed and 24 % tense. A day whose contacts weigh
#: less than ``QUIET_WEIGHT`` is quiet; otherwise its harmony share (after the prior)
#: decides: flowing at or above ``FLOW_SHARE``, tense at or below ``TENSE_SHARE``.
QUIET_WEIGHT = 1.3
FLOW_SHARE, TENSE_SHARE = 0.66, 0.5
#: Pseudo-weight added to both sides, as in the synastry scores.
PRIOR = 0.3
DAY_BANDS: tuple[str, ...] = ("flow", "mixed", "tense", "quiet")


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="minutes")


class _Grid:
    """Hourly sample times over the padded run and which day of the run each one falls in."""

    def __init__(self, provider: EphemerisProvider, boundaries: list[datetime], pad_days: int):
        self.boundaries = [b.astimezone(UTC) for b in boundaries]
        self.n_days = len(boundaries) - 1
        self.start = self.boundaries[0] - timedelta(days=pad_days)
        hours = round((self.boundaries[-1] - self.start).total_seconds() / 3600) + pad_days * 24
        self.jd0 = provider.to_tt(self.start)
        self.jds = self.jd0 + np.arange(hours + 1, dtype=float) / SAMPLES_PER_DAY
        edges = np.array([(b - self.start).total_seconds() / 3600 for b in self.boundaries])
        #: Day index of every sample (-1 before the run, n_days after it).
        self.day = np.searchsorted(edges, np.arange(len(self.jds)), side="right") - 1
        self.edges = edges
        mids = (edges[:-1] + edges[1:]) / 2
        #: Sample nearest each day's midpoint.
        self.noon = np.rint(mids).astype(int)

    def moment(self, index: float) -> datetime:
        return self.start + timedelta(hours=float(index))

    def day_of(self, index: float) -> int:
        """Day of the run for a fractional sample index (-1 before, n_days after)."""
        return int(np.searchsorted(self.edges, index, side="right")) - 1

    def in_run(self, index: float) -> bool:
        return 0 <= self.day_of(index) < self.n_days


def _targets(natal: dict) -> list:
    skip = set() if natal.get("time_known", True) else {"moon"}
    return [p for p in natal_points(natal) if p.key in TARGETS and p.key not in skip]


def _aspects_for(body: Body, target: str) -> tuple[AspectDef, ...]:
    if body is not Body.MOON:
        return TRANSIT_ASPECTS
    if target not in MOON_TARGETS:
        return ()
    return tuple(a for a in TRANSIT_ASPECTS if a.key in MOON_ASPECTS)


def _day_orbs(grid: _Grid, distance: np.ndarray, run: dict, orb: float) -> list[list]:
    """``[[day, orb], …]``: closest approach on each day of the run the window touches (0 when exact)."""
    index = np.arange(int(np.ceil(run["start"])), int(np.floor(run["end"])) + 1)
    days, values = grid.day[index], np.abs(distance[index])
    keep = (days >= 0) & (days < grid.n_days) & (values <= orb)
    closest = np.full(grid.n_days, np.inf)
    np.minimum.at(closest, days[keep], values[keep])
    for t in run["exact"]:
        d = grid.day_of(t)
        if 0 <= d < grid.n_days:
            closest[d] = 0.0
    return [[int(d), round(float(closest[d]), 4)] for d in np.flatnonzero(np.isfinite(closest))]


def _transits(grid: _Grid, series: dict[Body, np.ndarray], natal: dict) -> list[dict]:
    events = []
    for body in FAST_BODIES:
        lons = series[body]
        for target in _targets(natal):
            factor = max(ORB_FACTOR.get(str(body), 1.0), ORB_FACTOR.get(target.key, 1.0))
            for aspect in _aspects_for(body, target.key):
                orb = aspect.orb * factor
                for side in _sides(aspect):
                    distance = np.asarray(wrap180(lons - (target.lon + side)), dtype=float)
                    for run in _windows(distance, orb):
                        days = _day_orbs(grid, distance, run, orb)
                        if not days:
                            continue
                        events.append(
                            {
                                "body": str(body),
                                "target": target.key,
                                "aspect": aspect.key,
                                "tone": TONE[aspect.key],
                                "orb": orb,
                                "start": _iso(grid.moment(run["start"])),
                                "end": _iso(grid.moment(run["end"])),
                                "starts_before": run["starts_before"],
                                "ends_after": run["ends_after"],
                                "exact": [_iso(grid.moment(t)) for t in run["exact"]],
                                "days": days,
                            }
                        )
    return sorted(events, key=lambda e: (e["days"][0][0], (e["exact"] or [e["start"]])[0], e["body"]))


def _rising(values: np.ndarray, level: float) -> list[float]:
    """Fractional sample indices where ``values`` passes ``level`` going forward (mod 360)."""
    d = np.asarray(wrap180(values - level), dtype=float)
    out = []
    for i in np.flatnonzero((d[:-1] < 0) & (d[1:] >= 0)):
        a, b = d[i], d[i + 1]
        if b - a < 90:  # a real pass, not the wrap on the far side
            out.append(i + a / (a - b))
    return out


def _sign_index(lon: float) -> int:
    return int(np.floor((lon % 360.0) / 30.0)) % 12


def _lon_at(lons: np.ndarray, t: float) -> float:
    return float(np.interp(t, np.arange(len(lons)), np.unwrap(lons, period=360.0))) % 360.0


def _phases(grid: _Grid, series: dict[Body, np.ndarray], natal: dict) -> list[dict]:
    moon = series[Body.MOON]
    elongation = np.asarray(moon - series[Body.SUN], dtype=float)
    out = []
    for angle, kind in PHASES:
        for t in _rising(elongation, angle):
            if grid.in_run(t):
                out.append(
                    _event(grid, t, "phase", body="moon", phase=kind, lon=_lon_at(moon, t), natal=natal)
                )
    return out


def _ingresses(grid: _Grid, series: dict[Body, np.ndarray], natal: dict) -> list[dict]:
    out = []
    for body in SKY_BODIES:
        lons = series[body]
        signs = np.floor((lons % 360.0) / 30.0).astype(int) % 12
        for i in np.flatnonzero(signs[:-1] != signs[1:]):
            a, b = float(lons[i]), float(lons[i + 1])
            step = float(wrap180(b - a))
            cusp = 30.0 * (signs[i + 1] if step > 0 else signs[i])
            t = i + float(wrap180(cusp - a)) / step if step else float(i)
            if grid.in_run(t):
                out.append(
                    _event(
                        grid,
                        t,
                        "ingress",
                        body=str(body),
                        sign=SIGNS[signs[i + 1]],
                        previous=SIGNS[signs[i]],
                        retrograde=step < 0,
                    )
                )
    return out


def _stations(grid: _Grid, series: dict[Body, np.ndarray]) -> list[dict]:
    out = []
    half = STATION_SPAN // 2
    for body in STATION_BODIES:
        lons = series[body]
        slope = np.asarray(wrap180(lons[STATION_SPAN:] - lons[:-STATION_SPAN]), dtype=float)
        for i in np.flatnonzero(np.sign(slope[:-1]) != np.sign(slope[1:])):
            a, b = slope[i], slope[i + 1]
            t = i + half + (a / (a - b) if a != b else 0.0)
            if grid.in_run(t):
                direction = "retro" if b < 0 else "direct"
                out.append(
                    _event(grid, t, "station", body=str(body), direction=direction, lon=_lon_at(lons, t))
                )
    return out


def _house_changes(grid: _Grid, houses: dict[Body, list[int | None]]) -> list[dict]:
    out = []
    for body, values in houses.items():
        for i in range(len(values) - 1):
            if values[i] != values[i + 1] and grid.in_run(i + 0.5):
                out.append(
                    _event(grid, i + 0.5, "house", body=str(body), house=values[i + 1], previous=values[i])
                )
    return out


def _event(grid: _Grid, t: float, kind: str, *, natal: dict | None = None, **fields) -> dict:
    event = {"kind": kind, "at": _iso(grid.moment(t)), "day": grid.day_of(t), **fields}
    if "lon" in fields:
        event["lon"] = round(fields["lon"], 4)
        event["sign"] = SIGNS[_sign_index(fields["lon"])]
        if natal is not None:
            event["house"] = _house(natal, fields["lon"])
    return event


def _house(natal: dict, lon: float) -> int | None:
    houses = natal.get("houses")
    return house_of([c["lon"] for c in houses["cusps"]], lon) if houses else None


def daily_sky(
    provider: EphemerisProvider,
    natal: dict,
    boundaries: list[datetime],
    *,
    pad_days: int = PAD_DAYS,
) -> dict:
    """Transits, the Moon and the sky events for the days between consecutive ``boundaries``."""
    if len(boundaries) < 2:
        raise ValueError("need at least one day (two boundaries)")
    grid = _Grid(provider, boundaries, pad_days)
    raw = provider.longitudes(grid.jds, SKY_BODIES)
    series = {body: np.asarray(raw[body], dtype=float) for body in SKY_BODIES}
    # Houses only across the run itself (± a sample), where days are reported.
    lo = max(int(grid.edges[0]) - 1, 0)
    hi = min(int(np.ceil(grid.edges[-1])) + 1, len(grid.jds) - 1)
    houses: dict[Body, list[int | None]] = {
        body: [None] * lo + [_house(natal, float(lon)) for lon in series[body][lo : hi + 1]]
        for body in HOUSE_BODIES
    }
    days = []
    for d in range(grid.n_days):
        i = int(grid.noon[d])
        day = {}
        for body in HOUSE_BODIES:
            day[str(body)] = {"sign": SIGNS[_sign_index(series[body][i])], "house": houses[body][i]}
        days.append(day)
    events = _phases(grid, series, natal) + _stations(grid, series) + _ingresses(grid, series, natal)
    if natal.get("houses"):
        events += _house_changes(grid, houses)
    events.sort(key=lambda e: e["at"])
    return {
        "start": _iso(grid.boundaries[0]),
        "end": _iso(grid.boundaries[-1]),
        "n_days": grid.n_days,
        "transits": _transits(grid, series, natal),
        "days": days,
        "events": events,
    }


# --- scores ----------------------------------------------------------------------------


def tightness(orb_today: float, orb: float) -> float:
    closeness = max(0.0, 1.0 - orb_today / orb) if orb else 1.0
    return C.EDGE_TIGHTNESS + (1.0 - C.EDGE_TIGHTNESS) * closeness


def ease(transit: dict) -> float:
    """Harmony share of a transit: the synastry rules, with the MC as easy as the Ascendant."""
    a, b, kind = transit["body"], transit["target"], transit["aspect"]
    if kind == "conjunction":
        return min(C.CONJUNCTION_EASE.get(a, MC_EASE), C.CONJUNCTION_EASE.get(b, MC_EASE))
    base = C.BASE_EASE[kind]
    if base < 1.0:
        base = min(1.0, base + max(C.HARD_EASE.get(a, 0.0), C.HARD_EASE.get(b, 0.0)))
    return base


def weight(transit: dict, orb_today: float) -> float:
    return (
        C.ASPECT_WEIGHT[transit["aspect"]]
        * BODY_WEIGHT[transit["body"]]
        * TARGET_WEIGHT[transit["target"]]
        * tightness(orb_today, transit["orb"])
    )


def band(harmony: float, tension: float) -> str:
    total = harmony + tension
    if total < QUIET_WEIGHT:
        return "quiet"
    share = (harmony + PRIOR) / (total + 2 * PRIOR)
    if share >= FLOW_SHARE:
        return "flow"
    if share <= TENSE_SHARE:
        return "tense"
    return "mixed"


def day_scores(transits: list[dict], n_days: int) -> list[dict]:
    """Per day: harmony and tension weight of the transits active that day, and the day's band."""
    harmony, tension = [0.0] * n_days, [0.0] * n_days
    for transit in transits:
        share = ease(transit)
        for d, orb_today in transit["days"]:
            w = weight(transit, orb_today)
            harmony[d] += w * share
            tension[d] += w * (1.0 - share)
    return [
        {"harmony": round(h, 3), "tension": round(t, 3), "band": band(h, t)}
        for h, t in zip(harmony, tension, strict=True)
    ]

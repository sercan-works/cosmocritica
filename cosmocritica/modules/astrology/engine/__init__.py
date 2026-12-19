"""Pure Western-astrology calculation engine (no Django).

Public API, returning JSON-serialisable dicts with language-neutral keys:

* :func:`compute_natal`: positions, houses, aspects and chart-wide features for one birth
* :func:`input_hash`: fingerprint that decides when a stored result is stale
* :func:`scan_window` (in :mod:`.uncertainty`): what changes across an uncertain birth time

Unlike Human Design, the birthplace matters: it sets the houses and the angles. Without
a birth time (``time_known=False``, instant = local noon by convention) houses, angles,
their aspects, hemispheres and the chart ruler are left out.

``ENGINE_VERSION`` semantics: PATCH = labels only; MINOR = derived logic changed
(aspects, orbs, dignities…: recompute); MAJOR = positions changed (provider, node
mode, ΔT, Chiron table, house formulas).
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from cosmocritica.astro.bodies import WESTERN_BODIES
from cosmocritica.astro.houses import DEFAULT_SYSTEM, HouseSystem, compute_houses
from cosmocritica.astro.motion import motions
from cosmocritica.astro.provider import EphemerisProvider, NodeMode

from .analysis import analyze
from .aspects import find_aspects
from .chart import angle_positions, aspect_points, body_positions, house_positions
from .uncertainty import scan_window

ENGINE_VERSION = "1.0.0"


def _engine_minor() -> str:
    return ".".join(ENGINE_VERSION.split(".")[:2])


def input_hash(
    birth_utc: datetime,
    provider_id: str,
    *,
    latitude: float,
    longitude: float,
    house_system: str = DEFAULT_SYSTEM,
    node_mode: str = NodeMode.TRUE,
    time_known: bool = True,
) -> str:
    payload = "|".join(
        (
            birth_utc.astimezone(UTC).isoformat(),
            f"{float(latitude):.6f}",
            f"{float(longitude):.6f}",
            str(house_system),
            str(node_mode),
            "time" if time_known else "notime",
            provider_id,
            _engine_minor(),
        )
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def compute_natal(
    provider: EphemerisProvider,
    birth_utc: datetime,
    latitude: float,
    longitude: float,
    *,
    house_system: HouseSystem = DEFAULT_SYSTEM,
    node_mode: NodeMode = NodeMode.TRUE,
    time_known: bool = True,
) -> dict:
    jd = provider.to_tt(birth_utc)
    houses = compute_houses(provider, jd, latitude, longitude, house_system) if time_known else None
    bodies = body_positions(motions(provider, jd, WESTERN_BODIES, node_mode), houses)
    angles = angle_positions(houses)
    return {
        "engine_version": ENGINE_VERSION,
        "provider": provider.id,
        "node_mode": str(node_mode),
        "input_hash": input_hash(
            birth_utc,
            provider.id,
            latitude=latitude,
            longitude=longitude,
            house_system=house_system,
            node_mode=node_mode,
            time_known=time_known,
        ),
        "birth_utc": birth_utc.astimezone(UTC).isoformat(),
        "location": {"lat": float(latitude), "lon": float(longitude)},
        "time_known": time_known,
        "bodies": bodies,
        "angles": angles,
        "houses": house_positions(houses),
        "aspects": find_aspects(aspect_points(bodies, angles)),
        **analyze(bodies, angles),
    }


__all__ = ["ENGINE_VERSION", "compute_natal", "input_hash", "scan_window"]

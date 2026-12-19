"""Synastry: two natal charts read against each other.

Aspects between person A's points (``a``) and person B's (``b``), with three
quarters of the natal orbs (``SYNASTRY_ASPECTS``), majors only. Both charts are
fixed moments, so there is no applying/separating. House overlays say in which
of the other person's houses each body (and angle) falls; they need the host's
birth time.
"""

from __future__ import annotations

from collections import Counter

from .aspects import find_aspects
from .data.aspects import SYNASTRY_ASPECTS, TONE
from .transits import natal_house, natal_points


def overlay(guest: dict, host: dict) -> dict[str, int] | None:
    """``{point: house}`` for the guest's bodies and angles in the host's houses."""
    if not host.get("houses"):
        return None
    points = {key: body["lon"] for key, body in guest["bodies"].items()}
    if guest.get("angles"):
        points |= {"asc": guest["angles"]["asc"]["lon"], "mc": guest["angles"]["mc"]["lon"]}
    return {key: natal_house(host, lon) for key, lon in points.items()}


def compute_synastry(a: dict, b: dict) -> dict:
    from . import ENGINE_VERSION

    aspects = find_aspects(natal_points(a), natal_points(b), SYNASTRY_ASPECTS)
    for aspect in aspects:
        del aspect["applying"]
    tones = Counter(TONE.get(x["aspect"], "blend") for x in aspects)
    return {
        "engine_version": ENGINE_VERSION,
        "input_hashes": [a["input_hash"], b["input_hash"]],
        "aspects": aspects,
        "tones": {tone: tones.get(tone, 0) for tone in ("soft", "hard", "blend")},
        "overlays": {"a_in_b": overlay(a, b), "b_in_a": overlay(b, a)},
    }

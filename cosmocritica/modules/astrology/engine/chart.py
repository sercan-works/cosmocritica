"""Turn astro-layer positions and houses into the chart's JSON parts."""

from __future__ import annotations

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.houses import Houses
from cosmocritica.astro.motion import Motion

from .aspects import Point
from .data.aspects import ASC, EXCLUDED_FROM_ASPECTS, MC
from .zodiac import dignities_of, zodiac_position


def body_positions(motions: dict[Body, Motion], houses: Houses | None) -> dict[str, dict]:
    out = {}
    for body, motion in motions.items():
        position = zodiac_position(motion.longitude)
        out[str(body)] = {
            **position,
            "speed": motion.speed,
            "retrograde": motion.retrograde,
            "house": houses.house_of(position["lon"]) if houses else None,
            "dignities": dignities_of(body, position["sign"]),
        }
    return out


def angle_positions(houses: Houses | None) -> dict | None:
    if houses is None:
        return None
    return {
        "asc": zodiac_position(houses.asc),
        "mc": zodiac_position(houses.mc),
        "dsc": zodiac_position(houses.asc + 180.0),
        "ic": zodiac_position(houses.mc + 180.0),
    }


def house_positions(houses: Houses | None) -> dict | None:
    if houses is None:
        return None
    return {
        "requested": str(houses.requested),
        "system": str(houses.system),
        "cusps": [zodiac_position(c) for c in houses.cusps],
    }


def aspect_points(bodies: dict[str, dict], angles: dict | None) -> list[Point]:
    points = [
        Point(key, b["lon"], b["speed"]) for key, b in bodies.items() if key not in EXCLUDED_FROM_ASPECTS
    ]
    if angles:
        points += [Point(ASC, angles["asc"]["lon"]), Point(MC, angles["mc"]["lon"])]
    return points

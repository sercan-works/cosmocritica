"""Generate Swiss Ephemeris reference data for the Western-astrology layer.

Covers what generate_reference.py does not: house cusps and angles, Chiron, mean
Lilith, the mean node and daily speeds. Runs ONLY in the separate `.venv-validation`
(pyswisseph is AGPL and must never enter the application). Chiron needs the asteroid
file seas_18.se1 next to sepl_18/semo_18 (see README.md).

    .venv-validation/bin/python -I tools/validation/generate_western_reference.py \
        --ephe var/swisseph --n 600 --seed 7 \
        --out cosmocritica/astro/tests/fixtures/western_reference.json

Houses are keyed by UT1 (``jd_ut``), so the test can reproduce the exact sidereal time
regardless of the two libraries' different ΔT models; body positions are keyed by TT.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import swisseph as swe

BODIES = {
    "sun": swe.SUN,
    "moon": swe.MOON,
    "mercury": swe.MERCURY,
    "venus": swe.VENUS,
    "mars": swe.MARS,
    "jupiter": swe.JUPITER,
    "saturn": swe.SATURN,
    "uranus": swe.URANUS,
    "neptune": swe.NEPTUNE,
    "pluto": swe.PLUTO,
    "north_node": swe.TRUE_NODE,
    "chiron": swe.CHIRON,
    "lilith": swe.MEAN_APOG,
}
FLAGS = swe.FLG_SWIEPH | swe.FLG_SPEED
SYSTEMS = {"placidus": b"P", "porphyry": b"O", "equal": b"E", "whole_sign": b"W"}

JD_1851 = 2397123.5
JD_2148 = 2505778.5


def bodies(jd_tt: float) -> dict:
    out = {}
    for name, body in BODIES.items():
        xx, _ret = swe.calc(jd_tt, body, FLAGS)
        out[name] = [round(xx[0], 9), round(xx[3], 9)]
    mean_node, _ret = swe.calc(jd_tt, swe.MEAN_NODE, FLAGS)
    out["mean_node"] = [round(mean_node[0], 9), round(mean_node[3], 9)]
    return out


def houses(jd_ut: float, lat: float, lon: float) -> dict:
    out = {}
    for name, code in SYSTEMS.items():
        try:
            cusps, ascmc = swe.houses_ex(jd_ut, lat, lon, code)
        except swe.Error:
            out[name] = None  # Placidus beyond the polar circles
            continue
        out[name] = {
            "cusps": [round(c, 9) for c in cusps],
            "asc": round(ascmc[0], 9),
            "mc": round(ascmc[1], 9),
            "armc": round(ascmc[2], 9),
        }
    return out


def places(n: int, rng: random.Random) -> list[tuple[float, float]]:
    """Mostly inhabited latitudes, plus samples near and beyond the polar circles."""
    polar = n // 10
    near = n // 10
    out = [(rng.uniform(-66.0, 66.0), rng.uniform(-180.0, 180.0)) for _ in range(n - polar - near)]
    out += [(rng.choice((-1, 1)) * rng.uniform(60.0, 66.4), rng.uniform(-180.0, 180.0)) for _ in range(near)]
    out += [(rng.choice((-1, 1)) * rng.uniform(66.7, 80.0), rng.uniform(-180.0, 180.0)) for _ in range(polar)]
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ephe", type=Path, required=True)
    parser.add_argument("--n", type=int, default=600)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    swe.set_ephe_path(str(args.ephe))
    rng = random.Random(args.seed)
    rows = []
    for lat, lon in places(args.n, rng):
        jd_ut = rng.uniform(JD_1851, JD_2148)
        jd_tt = jd_ut + swe.deltat(jd_ut)
        rows.append(
            {
                "jd_ut": round(jd_ut, 9),
                "jd_tt": round(jd_tt, 9),
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "bodies": bodies(jd_tt),
                "houses": houses(jd_ut, lat, lon),
            }
        )
    meta = {
        "generator": "tools/validation/generate_western_reference.py",
        "swisseph_version": swe.version,
        "ephemeris": "Swiss Ephemeris .se1 (sepl_18, semo_18, seas_18)",
        "flags": "FLG_SWIEPH|FLG_SPEED (apparent, geocentric, true equinox of date)",
        "bodies": "[longitude, speed] in degrees and degrees/day; lilith = MEAN_APOG",
        "houses": "swe.houses_ex at jd_ut; null = system undefined at that latitude",
        "seed": args.seed,
        "n": len(rows),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"meta": meta, "samples": rows}, separators=(",", ":")))
    print(f"wrote {len(rows)} samples → {args.out}")


if __name__ == "__main__":
    main()

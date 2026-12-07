"""Generate Swiss Ephemeris reference positions for engine validation.

Runs ONLY in the separate `.venv-validation` (pyswisseph is AGPL and must never be
installed into, imported by, or shipped with the application). Output is plain
numbers (a data fixture), committed to the repository.

    .venv-validation/bin/python -I tools/validation/generate_reference.py \
        --ephe var/swisseph --n 1000 --seed 42 \
        --out cosmocritica/modules/humandesign/tests/fixtures/reference_activations.json

Swiss Ephemeris reads its own .se1 files (DE431-based), so the comparison is
between two independent ephemerides: Skyfield+DE440s vs Swiss Ephemeris.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import UTC, datetime, timedelta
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
}
FLAGS = swe.FLG_SWIEPH


def positions(jd_tt: float) -> dict[str, float]:
    out = {}
    for name, body in BODIES.items():
        xx, _ret = swe.calc(jd_tt, body, FLAGS)
        out[name] = round(xx[0], 8)
    return out


def utc_to_tt(when: datetime) -> float:
    seconds = when.second + when.microsecond / 1e6
    jd_et, _jd_ut1 = swe.utc_to_jd(
        when.year, when.month, when.day, when.hour, when.minute, seconds, swe.GREG_CAL
    )
    return jd_et


def samples(n: int, seed: int) -> list[datetime]:
    rng = random.Random(seed)

    def between(a: datetime, b: datetime) -> datetime:
        span = int((b - a).total_seconds())
        return a + timedelta(seconds=rng.randrange(span))

    edges = n // 20
    out = [between(datetime(1851, 1, 1, tzinfo=UTC), datetime(1900, 1, 1, tzinfo=UTC)) for _ in range(edges)]
    out += [
        between(datetime(2100, 1, 1, tzinfo=UTC), datetime(2148, 12, 31, tzinfo=UTC)) for _ in range(edges)
    ]
    out += [
        between(datetime(1851, 1, 1, tzinfo=UTC), datetime(2148, 12, 31, tzinfo=UTC))
        for _ in range(n - 2 * edges)
    ]
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ephe", type=Path, required=True)
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    swe.set_ephe_path(str(args.ephe))
    rows = []
    for when in samples(args.n, args.seed):
        jd = utc_to_tt(when)
        p = positions(jd)
        target = (p["sun"] - 88.0) % 360.0
        design_jd = swe.solcross(target, jd - 96.0, FLAGS)
        rows.append(
            {
                "utc": when.isoformat(),
                "jd_tt": round(jd, 9),
                "p": p,
                "design_jd_tt": round(design_jd, 9),
                "d": positions(design_jd),
            }
        )
    meta = {
        "generator": "tools/validation/generate_reference.py",
        "swisseph_version": swe.version,
        "ephemeris": "Swiss Ephemeris .se1 (sepl_18, semo_18)",
        "flags": "FLG_SWIEPH (apparent, geocentric, true equinox of date); node = TRUE_NODE",
        "seed": args.seed,
        "n": len(rows),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"meta": meta, "samples": rows}, separators=(",", ":")))
    print(f"wrote {len(rows)} samples → {args.out}")


if __name__ == "__main__":
    main()

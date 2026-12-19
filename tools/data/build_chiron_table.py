"""Build the 2060 Chiron state table (and its test reference) from the JPL Horizons API.

Chiron is not in DE440s. This fetches barycentric ICRF positions and velocities
(TDB, au, au/day) for the DE440s span plus a margin, and writes the table read by
``cosmocritica.astro.chiron``. Horizons refines Chiron's orbit as observations come in,
so the table is generated once and committed rather than downloaded at deploy time.

    .venv/bin/python -I tools/data/build_chiron_table.py \
        --out cosmocritica/astro/data/chiron.npz --check \
        --reference cosmocritica/astro/tests/fixtures/chiron_horizons.json

``--check`` also fetches the grid midpoints (the worst case for interpolation) and
reports the largest position error, in au and as an angle seen from Earth.
``--reference`` writes Horizons' own apparent geocentric ecliptic longitudes at seeded
random instants, an end-to-end check of the observation pipeline.

If Python cannot verify HTTPS certificates (python.org builds without "Install
Certificates"), point ``SSL_CERT_FILE`` at certifi's bundle.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cosmocritica.astro.chiron import ChironTable  # noqa: E402

API = "https://ssd.jpl.nasa.gov/api/horizons.api"
# DE440s covers 1849-12-26 .. 2150-01-22; keep a margin on both sides.
START = "1849-10-01"
STOP = "2150-04-30"
#: Reference instants are drawn from inside the DE440s span (TT Julian dates).
REFERENCE_SPAN = (2396800.0, 2506300.0)
#: Chiron is never closer than ~7.5 au to Earth; used to turn au errors into angles.
MIN_GEOCENTRIC_AU = 7.0


def request(**params: str) -> tuple[list[str], list[str]]:
    """Run one Horizons query; return (header lines, table rows split on commas)."""
    query = {"format": "text", "COMMAND": "'2060;'", "MAKE_EPHEM": "YES", "CSV_FORMAT": "YES", **params}
    with urllib.request.urlopen(f"{API}?{urllib.parse.urlencode(query)}", timeout=300) as response:
        text = response.read().decode()
    if "$$SOE" not in text:
        raise SystemExit(f"Horizons returned no table:\n{text[:2000]}")
    header, _, rest = text.partition("$$SOE")
    body, _, _ = rest.partition("$$EOE")
    rows = [[p.strip() for p in line.split(",")] for line in body.strip().splitlines()]
    return header.splitlines(), rows


def fetch_states(start: str, stop: str, step_days: int) -> tuple[np.ndarray, list[str]]:
    header, rows = request(
        OBJ_DATA="YES",
        EPHEM_TYPE="VECTORS",
        CENTER="'500@0'",
        START_TIME=f"'{start}'",
        STOP_TIME=f"'{stop}'",
        STEP_SIZE=f"'{step_days} d'",
        VEC_TABLE="2",
        REF_SYSTEM="ICRF",
        REF_PLANE="FRAME",
        OUT_UNITS="AU-D",
        VEC_LABELS="NO",
        VEC_CORR="NONE",
        TIME_TYPE="TDB",
    )
    return np.array([[float(r[0]), *(float(v) for v in r[2:8])] for r in rows]), header


def fetch_apparent(jds_tt: list[float]) -> tuple[list[dict], list[str]]:
    """Horizons quantity 31: apparent geocentric ecliptic-of-date longitude and latitude."""
    samples, header = [], []
    for i in range(0, len(jds_tt), 20):
        chunk = jds_tt[i : i + 20]
        header, rows = request(
            OBJ_DATA="NO",
            EPHEM_TYPE="OBSERVER",
            CENTER="'500@399'",
            TLIST="'" + "','".join(f"{jd:.6f}" for jd in chunk) + "'",
            TIME_TYPE="TT",
            CAL_FORMAT="JD",
            QUANTITIES="'31'",
            ANG_FORMAT="DEG",
            EXTRA_PREC="YES",
        )
        samples += [{"jd_tt": float(r[0]), "lon": float(r[3]), "lat": float(r[4])} for r in rows]
    return samples, header


def provenance(header: list[str]) -> dict:
    def find(prefix: str) -> str:
        return next((line.strip() for line in header if line.strip().startswith(prefix)), "")

    meta = {
        "source": "NASA/JPL Horizons API (https://ssd.jpl.nasa.gov/horizons/)",
        "target": find("Target body name"),
        "record": find("Rec #"),
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "generator": "tools/data/build_chiron_table.py",
    }
    return {key: value for key, value in meta.items() if value}


def build_table(out: Path, step_days: int, check: bool) -> None:
    table, header = fetch_states(START, STOP, step_days)
    jd = table[:, 0]
    if not np.allclose(np.diff(jd), step_days, atol=1e-9):
        raise SystemExit("Horizons returned a non-uniform grid.")
    meta = {
        **provenance(header),
        "center": next((h.strip() for h in header if h.strip().startswith("Center body name")), ""),
        "frame": "ICRF, Solar System Barycenter, geometric states, TDB, au and au/day",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        jd0=np.float64(jd[0]),
        step=np.float64(step_days),
        pos=table[:, 1:4],
        vel=table[:, 4:7],
        meta=np.array(json.dumps(meta)),
    )
    print(f"wrote {len(jd)} states, {jd[0]:.1f}..{jd[-1]:.1f} TDB, step {step_days} d → {out}")
    print(f"{meta['target']} | {meta['record']}")

    if check:
        half = step_days / 2
        mids, _ = fetch_states(f"JD{jd[0] + half:.1f}", f"JD{jd[-1] - half:.1f}", step_days)
        pos, _vel = ChironTable(out).state(mids[:, 0])
        err = np.linalg.norm(pos.T - mids[:, 1:4], axis=1)
        arcsec = np.degrees(err.max() / MIN_GEOCENTRIC_AU) * 3600
        print(
            f"midpoint check: {len(mids)} points, max error {err.max():.3e} au (≤ {arcsec:.2e}″ from Earth)"
        )


def build_reference(out: Path, n: int, seed: int) -> None:
    rng = random.Random(seed)
    jds = sorted(rng.uniform(*REFERENCE_SPAN) for _ in range(n))
    samples, header = fetch_apparent(jds)
    meta = {
        **provenance(header),
        "quantity": "31: observer (geocentre) IAU76/80 ecliptic-of-date apparent longitude/latitude, degrees",
        "seed": seed,
        "n": len(samples),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"meta": meta, "samples": samples}, indent=1))
    print(f"wrote {len(samples)} Horizons apparent positions → {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, help="Write the state table (.npz) here.")
    parser.add_argument("--step-days", type=int, default=32)
    parser.add_argument("--check", action="store_true", help="Measure the error at the grid midpoints.")
    parser.add_argument("--reference", type=Path, help="Write the Horizons apparent-position fixture here.")
    parser.add_argument("--reference-n", type=int, default=40)
    parser.add_argument("--seed", type=int, default=2060)
    args = parser.parse_args()
    if not args.out and not args.reference:
        parser.error("give --out, --reference or both")

    if args.out:
        build_table(args.out, args.step_days, args.check)
    if args.reference:
        build_reference(args.reference, args.reference_n, args.seed)


if __name__ == "__main__":
    main()

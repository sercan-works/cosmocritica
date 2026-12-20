"""What changes across an uncertain birth-time window?

The Ascendant moves about a degree every four minutes, so even a ±30 minute window can
change the rising sign and the houses planets fall in. Same output shape as the Human
Design scan: value shares per attribute, the attributes that stay certain, and the
sequence of values for those that change.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from cosmocritica.astro.bodies import WESTERN_BODIES
from cosmocritica.astro.houses import DEFAULT_SYSTEM, HouseSystem
from cosmocritica.astro.provider import EphemerisProvider, NodeMode

from .sampling import sample_window
from .zodiac import sign_of


def scan_window(
    provider: EphemerisProvider,
    start_utc: datetime,
    end_utc: datetime,
    latitude: float,
    longitude: float,
    *,
    house_system: HouseSystem = DEFAULT_SYSTEM,
    step_minutes: float = 4.0,
    node_mode: NodeMode = NodeMode.TRUE,
) -> dict:
    samples = sample_window(
        provider,
        start_utc,
        end_utc,
        latitude,
        longitude,
        house_system=house_system,
        step_minutes=step_minutes,
        node_mode=node_mode,
    )
    count = samples.count

    sequences: dict[str, list] = {}
    tallies: dict[str, Counter] = {}

    def record(key: str, value) -> None:
        tallies.setdefault(key, Counter())[value] += 1
        seq = sequences.setdefault(key, [])
        if not seq or seq[-1] != value:
            seq.append(value)

    for i, houses in enumerate(samples.houses):
        record("asc_sign", sign_of(houses.asc))
        record("mc_sign", sign_of(houses.mc))
        for body in WESTERN_BODIES:
            lon = float(samples.lons[body][i])
            record(f"sign:{body}", sign_of(lon))
            record(f"house:{body}", houses.house_of(lon))

    attributes = {
        key: [{"value": v, "share": round(n / count, 3)} for v, n in counter.most_common()]
        for key, counter in tallies.items()
    }
    return {
        "window_utc": [start_utc.isoformat(), end_utc.isoformat()],
        "samples": count,
        "step_minutes": step_minutes,
        "attributes": attributes,
        "certain": [k for k, v in attributes.items() if len(v) == 1],
        "changing": {k: v for k, v in sequences.items() if len(v) > 1},
    }

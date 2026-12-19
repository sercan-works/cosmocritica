"""What changes across an uncertain birth-time window?

The Ascendant moves about a degree every four minutes, so even a ±30 minute window can
change the rising sign and the houses planets fall in. Same output shape as the Human
Design scan: value shares per attribute, the attributes that stay certain, and the
sequence of values for those that change.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

import numpy as np

from cosmocritica.astro.bodies import WESTERN_BODIES
from cosmocritica.astro.houses import DEFAULT_SYSTEM, HouseSystem, houses_from_ramc
from cosmocritica.astro.provider import EphemerisProvider, NodeMode, normalize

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
    start, end = provider.to_tt(start_utc), provider.to_tt(end_utc)
    # The small epsilon keeps float noise (119.99999… minutes) from dropping the last sample.
    count = max(2, int((end - start) * 1440 / step_minutes + 1e-6) + 1)
    jds = np.linspace(start, end, count)
    lons = provider.longitudes(jds, WESTERN_BODIES, node_mode=node_mode)
    ramcs = normalize(np.asarray(provider.sidereal_time(jds)) + longitude)
    obliquities = np.asarray(provider.true_obliquity(jds))

    sequences: dict[str, list] = {}
    tallies: dict[str, Counter] = {}

    def record(key: str, value) -> None:
        tallies.setdefault(key, Counter())[value] += 1
        seq = sequences.setdefault(key, [])
        if not seq or seq[-1] != value:
            seq.append(value)

    for i in range(count):
        houses = houses_from_ramc(float(ramcs[i]), float(obliquities[i]), latitude, house_system)
        record("asc_sign", sign_of(houses.asc))
        record("mc_sign", sign_of(houses.mc))
        for body in WESTERN_BODIES:
            lon = float(lons[body][i])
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

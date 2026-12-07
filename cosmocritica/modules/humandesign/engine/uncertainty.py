"""What changes across an uncertain birth-time window?"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

import numpy as np

from cosmocritica.astro.bodies import HD_BODIES
from cosmocritica.astro.provider import EphemerisProvider, NodeMode

from .activation import activation_from_longitude
from .analysis import analyze_personal
from .positions import design_jd

TRACKED = ("type", "authority", "profile", "definition")


def scan_window(
    provider: EphemerisProvider,
    start_utc: datetime,
    end_utc: datetime,
    *,
    step_minutes: float = 4.0,
    node_mode: NodeMode = NodeMode.TRUE,
) -> dict:
    start, end = provider.to_tt(start_utc), provider.to_tt(end_utc)
    count = max(2, int((end - start) * 1440 / step_minutes) + 1)
    jds = np.linspace(start, end, count)
    p_lons = provider.longitudes(jds, HD_BODIES, node_mode=node_mode)
    d_lons = provider.longitudes(design_jd(provider, jds), HD_BODIES, node_mode=node_mode)

    tallies: dict[str, Counter] = {k: Counter() for k in (*TRACKED, "cross", "variables")}
    gate_lines: dict[str, list[str]] = {}
    for i in range(count):
        personality = {str(b): activation_from_longitude(str(b), float(p_lons[b][i])) for b in HD_BODIES}
        design = {str(b): activation_from_longitude(str(b), float(d_lons[b][i])) for b in HD_BODIES}
        result = analyze_personal(personality, design)
        for key in TRACKED:
            tallies[key][result[key]] += 1
        tallies["cross"][result["cross"]["key"]] += 1
        tallies["variables"][result["variables"]["notation"]] += 1
        for side, acts in (("p", personality), ("d", design)):
            for body, act in acts.items():
                seq = gate_lines.setdefault(f"{side}:{body}", [])
                if not seq or seq[-1] != act.gate_line:
                    seq.append(act.gate_line)

    attributes = {
        key: [{"value": v, "share": round(n / count, 3)} for v, n in counter.most_common()]
        for key, counter in tallies.items()
    }
    changing = {k: v for k, v in gate_lines.items() if len(v) > 1}
    return {
        "window_utc": [start_utc.isoformat(), end_utc.isoformat()],
        "samples": count,
        "step_minutes": step_minutes,
        "attributes": attributes,
        "certain": [k for k, v in attributes.items() if len(v) == 1],
        "changing_activations": changing,
    }

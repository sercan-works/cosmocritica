"""Why this rising sign and not that one: what each piece of evidence changed.

Leave-one-out: each piece's effect is the result with every piece minus the result
without it. ``shift`` is that difference per sign (probability points); ``contrast`` is
its effect on the log-odds of the leading sign over the runner-up, the numbers behind
"three answers made the difference between Virgo and Libra". The explanation text is
written from this report; it never invents figures of its own.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .evidence import Evidence
from .grid import Grid
from .posterior import DEFAULT_FLOOR, infer, log_odds


def explain(
    grid: Grid,
    evidence: Sequence[Evidence],
    *,
    prior: np.ndarray | None = None,
    floor: float = DEFAULT_FLOOR,
    mass: float = 0.8,
) -> dict:
    """JSON-serialisable report: sign shares, likeliest time ranges and per-evidence effects."""
    keys = [item.key for item in evidence]
    if len(set(keys)) != len(keys):
        raise ValueError("Evidence keys must be unique.")
    full = infer(grid, evidence, prior=prior, floor=floor)
    shares = full.sign_shares()
    ranked = list(shares)
    leader = ranked[0]
    runner_up = ranked[1] if len(ranked) > 1 else None
    full_odds = log_odds(shares, leader, runner_up) if runner_up else None

    items = []
    for i, item in enumerate(evidence):
        without = infer(grid, [*evidence[:i], *evidence[i + 1 :]], prior=prior, floor=floor).sign_shares()
        entry = {
            "key": item.key,
            "kind": item.kind,
            "meta": dict(item.meta),
            "shift": {sign: round(shares[sign] - without.get(sign, 0.0), 4) for sign in ranked},
            "contrast": None,
        }
        rest_odds = log_odds(without, leader, runner_up) if runner_up else None
        if full_odds is not None and rest_odds is not None:
            entry["contrast"] = round(full_odds - rest_odds, 4)
        items.append(entry)

    factors = sorted(
        ({"key": e["key"], "log_odds": e["contrast"]} for e in items if e["contrast"] is not None),
        key=lambda f: -abs(f["log_odds"]),
    )
    return {
        "signs": [{"sign": sign, "p": round(p, 4)} for sign, p in shares.items()],
        "ranges": [r.to_dict() for r in full.credible_ranges(mass)],
        "mass": mass,
        "entropy_bits": round(full.entropy_bits(), 3),
        "evidence": items,
        "contrast": {"leader": leader, "runner_up": runner_up, "factors": factors} if runner_up else None,
    }

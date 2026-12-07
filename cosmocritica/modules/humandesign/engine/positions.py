"""Personality (birth) and Design (88° of solar arc earlier) activations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from cosmocritica.astro.bodies import HD_BODIES
from cosmocritica.astro.provider import EphemerisProvider, NodeMode, normalize
from cosmocritica.astro.solver import SUN_MEAN_RATE, solve_longitude

from .activation import Activation, activation_from_longitude

DESIGN_ARC_DEG = 88.0


@dataclass(frozen=True, slots=True)
class Imprint:
    """Both activation sets of one person."""

    birth_utc: datetime
    design_utc: datetime
    personality: dict[str, Activation]
    design: dict[str, Activation]
    provider_id: str
    node_mode: str


def design_jd(provider: EphemerisProvider, birth_jd: float | np.ndarray) -> float | np.ndarray:
    """TT Julian date(s) when the Sun stood 88° behind its birth position."""
    target = normalize(np.asarray(provider.sun_longitude(birth_jd)) - DESIGN_ARC_DEG)
    guess = np.asarray(birth_jd) - DESIGN_ARC_DEG / SUN_MEAN_RATE
    result = solve_longitude(provider.sun_longitude, target, guess)
    return float(result) if np.ndim(birth_jd) == 0 else result


def activations_at(
    provider: EphemerisProvider, jd_tt: float, node_mode: NodeMode = NodeMode.TRUE
) -> dict[str, Activation]:
    longitudes = provider.longitudes(jd_tt, HD_BODIES, node_mode=node_mode)
    return {str(body): activation_from_longitude(str(body), longitudes[body]) for body in HD_BODIES}


def compute_imprint(
    provider: EphemerisProvider, birth_utc: datetime, node_mode: NodeMode = NodeMode.TRUE
) -> Imprint:
    birth = provider.to_tt(birth_utc)
    design = design_jd(provider, birth)
    return Imprint(
        birth_utc=birth_utc,
        design_utc=provider.to_utc(design),
        personality=activations_at(provider, birth, node_mode),
        design=activations_at(provider, design, node_mode),
        provider_id=provider.id,
        node_mode=str(node_mode),
    )

"""Pure Human Design calculation engine (no Django).

Public API — everything returns JSON-serialisable dicts with language-neutral keys:

* :func:`compute_personal` — full bodygraph analysis for one birth instant
* :func:`compute_transit` — the sky right now
* :func:`compute_composite` — two stored personal results
* :func:`compute_penta` — 3–5 stored personal results
* :func:`input_hash` — fingerprint that decides when a stored result is stale

``ENGINE_VERSION`` semantics: PATCH = labels only; MINOR = derived logic changed
(recompute analysis); MAJOR = positions changed (provider, node mode, ΔT).
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from cosmocritica.astro.provider import EphemerisProvider, NodeMode

from .analysis import analyze_personal
from .composite import analyze_composite
from .penta import analyze_penta
from .positions import compute_imprint
from .transit import analyze_transit

ENGINE_VERSION = "1.0.0"


def _engine_minor() -> str:
    return ".".join(ENGINE_VERSION.split(".")[:2])


def input_hash(birth_utc: datetime, provider_id: str, node_mode: str = NodeMode.TRUE) -> str:
    payload = f"{birth_utc.astimezone(UTC).isoformat()}|{provider_id}|{node_mode}|{_engine_minor()}"
    return hashlib.sha256(payload.encode()).hexdigest()


def compute_personal(
    provider: EphemerisProvider, birth_utc: datetime, node_mode: NodeMode = NodeMode.TRUE
) -> dict:
    imprint = compute_imprint(provider, birth_utc, node_mode)
    return {
        "engine_version": ENGINE_VERSION,
        "provider": imprint.provider_id,
        "node_mode": imprint.node_mode,
        "input_hash": input_hash(birth_utc, imprint.provider_id, imprint.node_mode),
        "birth_utc": imprint.birth_utc.astimezone(UTC).isoformat(),
        "design_utc": imprint.design_utc.astimezone(UTC).isoformat(),
        "personality": {b: a.to_dict() for b, a in imprint.personality.items()},
        "design": {b: a.to_dict() for b, a in imprint.design.items()},
        **analyze_personal(imprint.personality, imprint.design),
    }


def active_gates(result: dict) -> dict[int, frozenset[str]]:
    """Recover ``{gate: {"p","d"}}`` from a stored personal result."""
    return {int(g): frozenset(s) for g, s in result["gates"].items()}


def compute_composite(a_result: dict, b_result: dict) -> dict:
    return {
        "engine_version": ENGINE_VERSION,
        **analyze_composite(active_gates(a_result), active_gates(b_result)),
    }


def compute_penta(results: list[dict]) -> dict:
    return {"engine_version": ENGINE_VERSION, **analyze_penta([active_gates(r) for r in results])}


def compute_transit(provider: EphemerisProvider, when_utc: datetime | None = None) -> dict:
    when = when_utc or datetime.now(UTC)
    return {"engine_version": ENGINE_VERSION, **analyze_transit(provider, when)}


__all__ = [
    "ENGINE_VERSION",
    "active_gates",
    "compute_composite",
    "compute_penta",
    "compute_personal",
    "compute_transit",
    "input_hash",
]

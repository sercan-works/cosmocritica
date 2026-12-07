"""Longitude → gate.line.color.tone.base, in exact integer arithmetic."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .data.fixing import FIXING
from .data.wheel import (
    BASE_UNITS,
    COLOR_UNITS,
    GATE_UNITS,
    LINE_UNITS,
    TONE_UNITS,
    UNITS_PER_DEGREE,
    WHEEL,
    WHEEL_START_DEG,
)


@dataclass(frozen=True, slots=True)
class Activation:
    body: str
    longitude: float
    gate: int
    line: int
    color: int
    tone: int
    base: int

    @property
    def gate_line(self) -> str:
        return f"{self.gate}.{self.line}"

    @property
    def fixing(self) -> str | None:
        """'exalted', 'detriment', 'juxtaposed' (both) or None."""
        exalted, detriment = FIXING.get((self.gate, self.line), (None, None))
        is_ex, is_det = exalted == self.body, detriment == self.body
        if is_ex and is_det:
            return "juxtaposed"
        if is_ex:
            return "exalted"
        if is_det:
            return "detriment"
        return None

    def to_dict(self) -> dict:
        return {
            "lon": round(self.longitude, 7),
            "gate": self.gate,
            "line": self.line,
            "color": self.color,
            "tone": self.tone,
            "base": self.base,
            "fixing": self.fixing,
        }

    @classmethod
    def from_dict(cls, body: str, data: dict) -> Activation:
        return cls(body, data["lon"], data["gate"], data["line"], data["color"], data["tone"], data["base"])


def activation_from_longitude(body: str, longitude: float) -> Activation:
    units = math.floor(((longitude - WHEEL_START_DEG) % 360.0) * UNITS_PER_DEGREE)
    units %= 360 * UNITS_PER_DEGREE  # guard against float rounding up to exactly 360°
    index, rest = divmod(units, GATE_UNITS)
    line, rest = divmod(rest, LINE_UNITS)
    color, rest = divmod(rest, COLOR_UNITS)
    tone, rest = divmod(rest, TONE_UNITS)
    base = rest // BASE_UNITS
    lon = float(longitude) % 360.0
    if lon >= 360.0:  # tiny negatives wrap to exactly 360.0 in floating point
        lon = 0.0
    return Activation(body, lon, WHEEL[index], line + 1, color + 1, tone + 1, base + 1)


def distance_to_boundary_deg(longitude: float, level: str) -> float:
    """Arc distance (°) from ``longitude`` to the nearest boundary of the given level.

    Used by tests to skip discrete comparisons that sit on a knife edge.
    """
    size = {"gate": GATE_UNITS, "line": LINE_UNITS, "color": COLOR_UNITS, "tone": TONE_UNITS}[level]
    pos = (((longitude - WHEEL_START_DEG) % 360.0) * UNITS_PER_DEGREE) % size
    return min(pos, size - pos) / UNITS_PER_DEGREE

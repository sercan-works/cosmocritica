"""The Rave Mandala: 64 gates around the zodiac, starting at 2°00' Aquarius.

Arithmetic is done in integer *quarter-arcseconds* so that boundaries are exact:
1° = 14 400 units; gate = 81 000; line = 13 500; color = 2 250; tone = 375; base = 75.
"""

WHEEL_START_DEG = 302.0  # gate 41 begins at 2°00'00" Aquarius

#: Gates in wheel order (index 0 = gate 41), increasing ecliptic longitude.
WHEEL: tuple[int, ...] = (
    41, 19, 13, 49, 30, 55, 37, 63, 22, 36, 25, 17, 21, 51, 42, 3,
    27, 24, 2, 23, 8, 20, 16, 35, 45, 12, 15, 52, 39, 53, 62, 56,
    31, 33, 7, 4, 29, 59, 40, 64, 47, 6, 46, 18, 48, 57, 32, 50,
    28, 44, 1, 43, 14, 34, 9, 5, 26, 11, 10, 58, 38, 54, 61, 60,
)  # fmt: skip

UNITS_PER_DEGREE = 14_400
GATE_UNITS = 81_000
LINE_UNITS = 13_500
COLOR_UNITS = 2_250
TONE_UNITS = 375
BASE_UNITS = 75

GATE_DEG = 360.0 / 64  # 5.625°
LINE_DEG = GATE_DEG / 6  # 0.9375°

WHEEL_INDEX: dict[int, int] = {gate: idx for idx, gate in enumerate(WHEEL)}

QUARTERS: tuple[str, ...] = ("initiation", "civilization", "duality", "mutation")


def opposite_gate(gate: int) -> int:
    """The gate exactly 180° away (Sun ↔ Earth, North ↔ South Node)."""
    return WHEEL[(WHEEL_INDEX[gate] + 32) % 64]


def quarter_of(gate: int) -> str:
    """Quarters start at gates 13, 2, 7 and 1 (wheel indices 2, 18, 34, 50)."""
    return QUARTERS[((WHEEL_INDEX[gate] - 2) % 64) // 16]


def gate_start_longitude(gate: int) -> float:
    return (WHEEL_START_DEG + WHEEL_INDEX[gate] * GATE_DEG) % 360.0

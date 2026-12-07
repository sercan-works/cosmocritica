import pytest
from hypothesis import given
from hypothesis import strategies as st

from cosmocritica.modules.humandesign.engine.activation import (
    activation_from_longitude,
    distance_to_boundary_deg,
)


def test_wheel_start_is_gate_41_line_1():
    act = activation_from_longitude("sun", 302.0)
    assert (act.gate, act.line, act.color, act.tone, act.base) == (41, 1, 1, 1, 1)


def test_just_before_wheel_start_is_gate_60_maximum_values():
    act = activation_from_longitude("sun", 302.0 - 1e-9)
    assert (act.gate, act.line, act.color, act.tone, act.base) == (60, 6, 6, 6, 5)


@pytest.mark.parametrize(
    ("lon", "gate"),
    [
        (358.25, 25),  # 28°15' Pisces
        (3.875, 17),  # 3°52'30" Aries
        (0.0, 25),
        (359.999999, 25),
    ],
)
def test_known_gate_starts(lon, gate):
    assert activation_from_longitude("sun", lon).gate == gate


def test_line_and_color_boundaries():
    start = 302.0
    assert activation_from_longitude("sun", start + 0.9375).line == 2
    assert activation_from_longitude("sun", start + 0.9375 - 1e-9).line == 1
    assert activation_from_longitude("sun", start + 0.15625).color == 2
    assert activation_from_longitude("sun", start + 0.15625 / 6).tone == 2
    eps = 1e-9  # boundaries are exact in integer units, not in binary floats
    assert activation_from_longitude("sun", start + 0.15625 / 30 + eps).base == 2
    assert activation_from_longitude("sun", start + 0.15625 / 30 - eps).base == 1


@given(st.floats(min_value=0, max_value=359.9999999, allow_nan=False))
def test_opposite_point_shares_line_color_tone_base(lon):
    a = activation_from_longitude("sun", lon)
    b = activation_from_longitude("earth", (lon + 180.0) % 360.0)
    if distance_to_boundary_deg(lon, "tone") > 1e-9:
        assert (a.line, a.color, a.tone) == (b.line, b.color, b.tone)


@given(st.floats(min_value=-720, max_value=720, allow_nan=False))
def test_ranges(lon):
    a = activation_from_longitude("moon", lon)
    assert 1 <= a.gate <= 64
    assert 1 <= a.line <= 6
    assert 1 <= a.color <= 6
    assert 1 <= a.tone <= 6
    assert 1 <= a.base <= 5
    assert 0 <= a.longitude < 360


def test_serialisation_round_trip():
    a = activation_from_longitude("venus", 123.456)
    data = a.to_dict()
    assert data["fixing"] is None
    assert type(a).from_dict("venus", data).gate_line == a.gate_line


def test_fixing_marks(monkeypatch):
    from cosmocritica.modules.humandesign.engine import activation as mod

    monkeypatch.setattr(mod, "FIXING", {(41, 1): ("sun", "moon"), (41, 2): ("mars", "mars")})
    assert mod.activation_from_longitude("sun", 302.1).fixing == "exalted"
    assert mod.activation_from_longitude("moon", 302.1).fixing == "detriment"
    assert mod.activation_from_longitude("mars", 303.0).fixing == "juxtaposed"
    assert mod.activation_from_longitude("venus", 302.1).fixing is None


def test_gate_start_longitude():
    from cosmocritica.modules.humandesign.engine.data.wheel import gate_start_longitude

    assert gate_start_longitude(41) == 302.0
    assert gate_start_longitude(17) == pytest.approx(3.875)

from datetime import UTC, datetime, timedelta

import pytest

from cosmocritica.astro.bodies import Body
from cosmocritica.astro.solver import solve_longitude
from cosmocritica.modules.astrology.engine import scan_window

ISTANBUL = (41.0082, 28.9784)


def test_whole_day_window_sees_every_rising_sign(provider):
    noon = datetime(2024, 1, 1, 9, 45, tzinfo=UTC)  # local noon in Istanbul (UTC+3)
    scan = scan_window(provider, noon - timedelta(hours=12), noon + timedelta(hours=12), *ISTANBUL)
    assert scan["samples"] == 361
    assert len(scan["attributes"]["asc_sign"]) == 12
    assert "asc_sign" in scan["changing"]
    assert "sign:sun" in scan["certain"]
    assert sum(item["share"] for item in scan["attributes"]["asc_sign"]) == pytest.approx(1.0, abs=0.01)


def test_moon_ingress_inside_the_window(provider):
    # Find the Moon's entry into Libra (180°) after 2024-01-02 and scan ±2 hours around it.
    guess = provider.to_tt(datetime(2024, 1, 2, tzinfo=UTC))

    def moon(jd):
        return provider.longitudes(jd, [Body.MOON])[Body.MOON]

    ingress = provider.to_utc(solve_longitude(moon, 180.0, guess, rate_deg_per_day=13.2))
    scan = scan_window(provider, ingress - timedelta(hours=2), ingress + timedelta(hours=2), *ISTANBUL)
    assert scan["changing"]["sign:moon"] == ["virgo", "libra"]
    assert "sign:moon" not in scan["certain"]


def test_short_window_keeps_signs_certain(provider):
    birth = datetime(2024, 1, 1, 12, 30, tzinfo=UTC)  # Ascendant ≈ 7° Gemini
    scan = scan_window(provider, birth - timedelta(minutes=5), birth + timedelta(minutes=5), *ISTANBUL)
    assert {"asc_sign", "mc_sign", "sign:moon", "house:sun"} <= set(scan["certain"])
    assert scan["attributes"]["asc_sign"] == [{"value": "gemini", "share": 1.0}]


def test_ascendant_on_a_sign_boundary(provider):
    birth = datetime(2024, 1, 1, 12, tzinfo=UTC)  # Ascendant 0°29′ Gemini
    scan = scan_window(provider, birth - timedelta(minutes=5), birth + timedelta(minutes=5), *ISTANBUL)
    assert scan["changing"]["asc_sign"] == ["taurus", "gemini"]

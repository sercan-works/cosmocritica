"""End-to-end engine runs against the real ephemeris."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from cosmocritica.astro.provider import wrap180
from cosmocritica.astro.skyfield_provider import KERNEL_FILENAME, SkyfieldProvider
from cosmocritica.modules.humandesign.engine import (
    ENGINE_VERSION,
    compute_composite,
    compute_penta,
    compute_personal,
    compute_transit,
    input_hash,
)
from cosmocritica.modules.humandesign.engine.data.types import ALLOWED_AUTHORITIES
from cosmocritica.modules.humandesign.engine.uncertainty import scan_window

KERNEL = Path(__file__).resolve().parents[5] / "var" / "ephemeris" / KERNEL_FILENAME


@pytest.fixture(scope="module")
def provider():
    if not KERNEL.exists():
        pytest.skip("ephemeris missing")
    return SkyfieldProvider(KERNEL)


instants = st.datetimes(
    min_value=datetime(1851, 1, 1), max_value=datetime(2148, 12, 31), timezones=st.just(UTC)
)


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(when=instants)
def test_chart_invariants(provider, when):
    r = compute_personal(provider, when)
    p, d = r["personality"], r["design"]
    # Design Sun is exactly 88° behind the birth Sun.
    assert wrap180(p["sun"]["lon"] - d["sun"]["lon"] - 88.0) == pytest.approx(0.0, abs=1e-6)
    for side in (p, d):
        assert side["earth"]["line"] == side["sun"]["line"]
        assert side["south_node"]["line"] == side["north_node"]["line"]
    assert r["cross"]["consistent"]
    assert r["authority"] in ALLOWED_AUTHORITIES[r["type"]]
    assert r["engine_version"] == ENGINE_VERSION


def test_result_shape(provider):
    r = compute_personal(provider, datetime(1985, 6, 15, 11, 30, tzinfo=UTC))
    assert len(r["personality"]) == len(r["design"]) == 13
    assert set(r["centers"]) == {
        "head",
        "ajna",
        "throat",
        "g",
        "heart",
        "spleen",
        "solar_plexus",
        "sacral",
        "root",
    }
    assert r["variables"]["notation"].startswith("P")
    assert r["input_hash"] == input_hash(datetime(1985, 6, 15, 11, 30, tzinfo=UTC), r["provider"])
    assert datetime.fromisoformat(r["design_utc"]) < datetime.fromisoformat(r["birth_utc"])


def test_group_charts_from_stored_results(provider):
    base = datetime(1990, 1, 1, tzinfo=UTC)
    results = [compute_personal(provider, base + timedelta(days=37 * i)) for i in range(3)]
    composite = compute_composite(results[0], results[1])
    assert composite["connection_theme"].count("-") == 1
    penta = compute_penta(results)
    assert penta["members"] == 3


def test_transit(provider):
    t = compute_transit(provider, datetime(2026, 12, 7, 12, tzinfo=UTC))
    assert len(t["activations"]) == 13
    assert all(sources == ["t"] for sources in t["gates"].values())


def test_uncertainty_scan_over_a_day(provider):
    start = datetime(1992, 4, 2, 21, 0, tzinfo=UTC)  # local midnight in UTC+3
    scan = scan_window(provider, start, start + timedelta(hours=24), step_minutes=15)
    assert scan["samples"] == 97
    assert "p:moon" in scan["changing_activations"]  # the Moon always moves gates in a day
    for options in scan["attributes"].values():
        assert sum(o["share"] for o in options) == pytest.approx(1.0, abs=0.01)


def test_cli_prints_summary(provider, capsys, monkeypatch):
    from cosmocritica.modules.humandesign.engine import cli

    monkeypatch.setattr("sys.argv", ["cli", "--utc", "1985-06-15T11:30:00Z", "--kernel", str(KERNEL)])
    cli.main()
    out = capsys.readouterr().out
    assert "Type generator" in out
    monkeypatch.setattr(
        "sys.argv", ["cli", "--utc", "1985-06-15T11:30:00Z", "--kernel", str(KERNEL), "--full"]
    )
    cli.main()
    assert '"engine_version"' in capsys.readouterr().out

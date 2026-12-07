"""Regression snapshots: derived attributes for 36 diverse charts must not drift silently."""

from datetime import datetime
from pathlib import Path

import pytest
import yaml

from cosmocritica.astro.skyfield_provider import KERNEL_FILENAME, SkyfieldProvider
from cosmocritica.modules.humandesign.engine import compute_personal

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "golden_charts.yaml"
CHARTS = yaml.safe_load(FIXTURE.read_text())["charts"]
KERNEL = Path(__file__).resolve().parents[5] / "var" / "ephemeris" / KERNEL_FILENAME


@pytest.fixture(scope="module")
def provider():
    if not KERNEL.exists():
        pytest.skip("ephemeris missing")
    return SkyfieldProvider(KERNEL)


@pytest.mark.parametrize("chart", CHARTS, ids=lambda c: c["birth_utc"])
def test_golden_chart(provider, chart):
    r = compute_personal(provider, datetime.fromisoformat(chart["birth_utc"]))
    actual = {
        "type": r["type"],
        "authority": r["authority"],
        "profile": r["profile"],
        "definition": r["definition"],
        "split_kind": r["split_kind"],
        "cross": r["cross"]["key"],
        "variables": r["variables"]["notation"],
        "channels": [c["key"] for c in r["channels"]],
        "p_sun": f"{r['personality']['sun']['gate']}.{r['personality']['sun']['line']}",
        "d_sun": f"{r['design']['sun']['gate']}.{r['design']['sun']['line']}",
    }
    assert actual == chart["expected"]


def test_snapshot_covers_every_type():
    assert {c["expected"]["type"] for c in CHARTS} == {
        "generator",
        "manifesting_generator",
        "manifestor",
        "projector",
        "reflector",
    }

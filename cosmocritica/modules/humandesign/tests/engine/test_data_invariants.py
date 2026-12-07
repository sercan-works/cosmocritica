from collections import Counter

import pytest

from cosmocritica.modules.humandesign.engine.data.channels import CHANNELS
from cosmocritica.modules.humandesign.engine.data.crosses import CROSSES
from cosmocritica.modules.humandesign.engine.data.gates import GATES
from cosmocritica.modules.humandesign.engine.data.penta import CHANNELS as PENTA_CHANNELS
from cosmocritica.modules.humandesign.engine.data.types import PROFILES
from cosmocritica.modules.humandesign.engine.data.wheel import WHEEL, WHEEL_INDEX, opposite_gate, quarter_of
from cosmocritica.modules.humandesign.engine.graph import channels_of_gate, harmonic_gates


def test_wheel_is_a_permutation_matching_gate_table():
    assert sorted(WHEEL) == list(range(1, 65))
    for gate, row in GATES.items():
        assert WHEEL_INDEX[gate] == row.wheel_index


def test_gates_per_center():
    counts = Counter(row.center for row in GATES.values())
    assert counts == {
        "head": 3,
        "ajna": 6,
        "throat": 11,
        "g": 8,
        "heart": 4,
        "spleen": 7,
        "solar_plexus": 7,
        "sacral": 9,
        "root": 9,
    }


def test_quarters_follow_the_wheel():
    for gate, row in GATES.items():
        assert quarter_of(gate) == row.quarter


def test_channels():
    assert len(CHANNELS) == 36
    assert len({c.gates for c in CHANNELS}) == 36
    for row in CHANNELS:
        a, b = row.gates
        assert a < b
        assert GATES[a].center != GATES[b].center
    by_gate = channels_of_gate()
    assert all(by_gate[g] for g in GATES), "every gate belongs to at least one channel"
    assert {g for g, chs in by_gate.items() if len(chs) == 3} == {10, 20, 34, 57}
    assert sorted(harmonic_gates(34)) == [10, 20, 57]


def test_penta_channels_exist_in_the_bodygraph():
    keys = {c.gates for c in CHANNELS}
    assert set(PENTA_CHANNELS) <= keys


def test_cross_table_is_complete_and_unique():
    assert len(CROSSES) == 192
    keys = Counter((c.p_sun, c.angle) for c in CROSSES)
    assert set(keys.values()) == {1}
    assert {g for g, _ in keys} == set(range(1, 65))
    assert Counter(angle for _, angle in keys) == {"R": 64, "J": 64, "L": 64}


@pytest.mark.parametrize("row", CROSSES, ids=lambda r: f"{r.angle}-{r.p_sun}")
def test_cross_gates_follow_the_88_degree_arc(row):
    # 88° = 15 gates + 3.625°: the design sun sits 16 gates back for right-angle
    # profiles and 15 gates back for juxtaposition / left-angle ones.
    back = 16 if row.angle == "R" else 15
    assert row.p_earth == opposite_gate(row.p_sun)
    assert row.d_sun == WHEEL[(WHEEL_INDEX[row.p_sun] - back) % 64]
    assert row.d_earth == opposite_gate(row.d_sun)


def test_twelve_profiles():
    assert len(PROFILES) == 12

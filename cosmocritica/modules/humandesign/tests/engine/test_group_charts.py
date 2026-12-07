import pytest

from cosmocritica.modules.humandesign.engine.composite import analyze_composite, classify_channel
from cosmocritica.modules.humandesign.engine.penta import PentaSizeError, analyze_penta


def active(*gates):
    return {g: frozenset({"p"}) for g in gates}


@pytest.mark.parametrize(
    ("a", "b", "kind", "holder"),
    [
        ({34}, {20}, "electromagnetic", None),
        ({34, 20}, {34, 20}, "companionship", None),
        ({34, 20}, set(), "dominance", "A"),
        (set(), {34, 20}, "dominance", "B"),
        ({34, 20}, {20}, "compromise", "A"),
    ],
)
def test_channel_classification(a, b, kind, holder):
    result = classify_channel(a, b, (20, 34))
    assert result["kind"] == kind
    assert result["holder"] == holder


def test_no_connection_when_union_lacks_a_gate():
    assert classify_channel({34}, {34}, (20, 34)) is None


def test_composite_theme_and_counts():
    result = analyze_composite(active(34, 1), active(20, 8))
    kinds = {c["channel"]: c["kind"] for c in result["connections"]}
    assert kinds == {"20-34": "electromagnetic", "1-8": "electromagnetic"}
    assert result["counts"]["electromagnetic"] == 2
    assert result["connection_theme"] == "3-6"  # sacral, throat, G
    assert result["composite_type"] == "manifesting_generator"


def test_penta_size_limits():
    with pytest.raises(PentaSizeError):
        analyze_penta([active(1), active(8)])
    with pytest.raises(PentaSizeError):
        analyze_penta([active(1)] * 6)


def test_penta_contributors_channels_and_gaps():
    members = [active(1, 2), active(8, 14), active(5, 7, 31)]
    result = analyze_penta(members)
    assert result["gates"]["1"] == [0]
    assert result["gates"]["31"] == [2]
    channels = {c["channel"]: c for c in result["channels"]}
    assert channels["1-8"]["defined"]
    assert channels["7-31"]["held_by_one"] == [2]
    assert not channels["13-33"]["defined"]
    assert set(result["gaps"]) == {13, 33, 15, 29, 46}
    assert not result["upper_complete"]

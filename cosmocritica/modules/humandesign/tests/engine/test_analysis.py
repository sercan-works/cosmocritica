"""Type/authority/definition logic on synthetic gate sets (no ephemeris needed)."""

import pytest

from cosmocritica.modules.humandesign.engine.analysis import (
    cross_family,
    determine_authority,
    determine_type,
    projector_kind,
)
from cosmocritica.modules.humandesign.engine.data.types import ALLOWED_AUTHORITIES
from cosmocritica.modules.humandesign.engine.graph import analyze_topology


def topo(*gates: int):
    return analyze_topology({g: {"p"} for g in gates})


@pytest.mark.parametrize(
    ("gates", "hd_type", "authority", "kind"),
    [
        ((1,), "reflector", "lunar", None),
        ((), "reflector", "lunar", None),
        ((5, 15), "generator", "sacral", None),
        ((5, 15, 6, 59), "generator", "emotional", None),
        ((20, 34), "manifesting_generator", "sacral", None),
        ((20, 34, 6, 59), "manifesting_generator", "emotional", None),
        # Root → Spleen → Throat: any motor reaching the throat counts.
        ((3, 60, 32, 54, 20, 57), "manifesting_generator", "sacral", None),
        ((21, 45), "manifestor", "ego_manifested", None),
        ((35, 36), "manifestor", "emotional", None),
        ((32, 54, 20, 57), "manifestor", "splenic", None),
        # Heart → G → Throat is still ego *manifested*.
        ((25, 51, 1, 8), "manifestor", "ego_manifested", None),
        ((25, 51), "projector", "ego_projected", "energy"),
        ((1, 8), "projector", "self_projected", "classic"),
        ((4, 63), "projector", "mental", "mental"),
        ((4, 63, 17, 62), "projector", "mental", "mental"),
        ((10, 57), "projector", "splenic", "classic"),
        ((18, 58), "projector", "splenic", "energy"),
        ((19, 49), "projector", "emotional", "energy"),
    ],
)
def test_type_authority_matrix(gates, hd_type, authority, kind):
    t = topo(*gates)
    assert determine_type(t) == hd_type
    assert determine_authority(t) == authority
    assert projector_kind(t) == kind
    assert authority in ALLOWED_AUTHORITIES[hd_type]


def test_definition_single():
    t = topo(20, 34, 10, 57)
    assert t.definition == "single"
    assert t.split_kind is None


def test_simple_split_with_bridge_gate():
    # G–Sacral (2-14) and Throat–Ajna (23-43); gate 10 present → 20 bridges G and Throat.
    t = topo(2, 14, 23, 43, 10)
    assert t.definition == "split"
    assert t.split_kind == "simple"
    assert 20 in t.bridge_gates


def test_wide_split():
    # Head–Ajna (64-47) and Sacral–Root (3-60): needs at least two gates to join.
    t = topo(47, 64, 3, 60)
    assert t.definition == "split"
    assert t.split_kind == "wide"


def test_triple_and_quadruple_split():
    assert topo(47, 64, 3, 60, 21, 45).definition == "triple_split"
    assert topo(47, 64, 3, 60, 21, 45, 18, 58).definition in {"triple_split", "quadruple_split"}
    assert topo(47, 64, 9, 52, 21, 45, 30, 41, 10, 57).definition == "quadruple_split"


def test_center_states_and_hanging_gates():
    t = topo(20, 34, 61)
    assert t.center_states["sacral"] == "defined"
    assert t.center_states["head"] == "undefined"  # 61 hangs there
    assert t.center_states["root"] == "open"
    assert t.hanging_gates == (61,)


def test_unknown_gate_rejected():
    with pytest.raises(ValueError, match="Unknown gate"):
        analyze_topology({65: {"p"}})


@pytest.mark.parametrize(
    ("title", "family", "number"),
    [("The Sphinx 4", "The Sphinx", 4), ("Self Expression", "Self Expression", None), ("Laws 1", "Laws", 1)],
)
def test_cross_family(title, family, number):
    assert cross_family(title) == (family, number)


def test_invalid_profile_is_rejected():
    from cosmocritica.modules.humandesign.engine.activation import Activation
    from cosmocritica.modules.humandesign.engine.analysis import profile_of

    sun = Activation("sun", 0.0, 25, 1, 1, 1, 1)
    with pytest.raises(ValueError, match="Invalid profile"):
        profile_of(sun, Activation("sun", 0.0, 25, 2, 1, 1, 1))


def test_channel_lookup_by_key():
    from cosmocritica.modules.humandesign.engine.graph import channels_by_key

    ch = channels_by_key()["34-57"]
    assert ch.centers == ("sacral", "spleen")
    assert ch.circuit_group == "integration"

"""Layout invariants: every gate placed, nothing overlaps, channels never cut through centres."""

import itertools
import math
import re

import pytest

from cosmocritica.modules.humandesign.bodygraph.geometry import (
    BADGE_RADIUS,
    CENTER_SHAPES,
    CHANNEL_WIDTH,
    GATE_POSITIONS,
    ROUTES,
    channel_polyline,
    halves,
)
from cosmocritica.modules.humandesign.bodygraph.state import state_from_topology, tokens_for
from cosmocritica.modules.humandesign.bodygraph.svg import render_svg
from cosmocritica.modules.humandesign.engine.data.gates import GATES
from cosmocritica.modules.humandesign.engine.graph import analyze_topology, channel_index


def _segments(poly):
    return list(zip(poly, (*poly[1:], poly[0]), strict=True))


def _point_segment_distance(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def _inside(p, poly) -> bool:
    x, y = p
    inside = False
    for (x1, y1), (x2, y2) in _segments(poly):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _edge_distance(p, poly) -> float:
    return min(_point_segment_distance(p, a, b) for a, b in _segments(poly))


def test_every_gate_has_a_position():
    assert set(GATE_POSITIONS) == set(GATES)


@pytest.mark.parametrize("gate", sorted(GATES))
def test_anchor_on_outline_and_badge_inside(gate):
    anchor, badge = GATE_POSITIONS[gate]
    shape = CENTER_SHAPES[GATES[gate].center]
    assert _edge_distance(anchor, shape) < 0.75, "anchor must sit on its centre's outline"
    assert _inside(badge, shape)
    assert _edge_distance(badge, shape) >= BADGE_RADIUS + 0.5, "badge must not touch the outline"


def test_badges_never_overlap():
    items = sorted(GATE_POSITIONS.items())
    for i, (g1, (_, b1)) in enumerate(items):
        for g2, (_, b2) in items[i + 1 :]:
            assert math.dist(b1, b2) >= 2 * BADGE_RADIUS + 1, (g1, g2)


def test_routes_reference_real_channels():
    assert set(ROUTES) <= {c.key for c in channel_index()}


@pytest.mark.parametrize("channel", list(channel_index()), ids=lambda c: c.key)
def test_channel_never_crosses_another_centre(channel):
    poly = channel_polyline(channel.key, channel.gates)
    own = {GATES[g].center for g in channel.gates}
    for a, b in itertools.pairwise(poly):
        steps = max(2, int(math.dist(a, b)))
        for i in range(steps + 1):
            p = (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
            for center, shape in CENTER_SHAPES.items():
                if center in own:
                    continue
                assert not _inside(p, shape), f"{channel.key} enters {center} at {p}"
                assert _edge_distance(p, shape) >= CHANNEL_WIDTH / 2, f"{channel.key} grazes {center} at {p}"


def test_halves_split_each_channel_at_its_midpoint():
    hs = halves()
    assert len(hs) == 72
    by_channel = {}
    for h in hs:
        by_channel.setdefault(h.channel, []).append(h)
    for key, (h1, h2) in by_channel.items():
        assert h1.points[-1] == h2.points[-1], key
        l1 = sum(math.dist(a, b) for a, b in zip(h1.points, h1.points[1:], strict=False))
        l2 = sum(math.dist(a, b) for a, b in zip(h2.points, h2.points[1:], strict=False))
        assert abs(l1 - l2) < 0.05, key
        assert h1.points[0] == GATE_POSITIONS[h1.gate][0]


def test_tokens_normalise_sources():
    assert tokens_for(["p", "d"]) == ["d", "p"]
    assert tokens_for(["A:p", "A:d", "B:d"]) == ["m1", "m2"]
    assert tokens_for(["m0:p", "m3:d"]) == ["m1", "m4"]
    assert tokens_for(["t"]) == ["t"]


def test_svg_renders_state_as_classes():
    topo = analyze_topology({20: {"p"}, 34: {"d", "p"}, 1: {"d"}})
    from cosmocritica.modules.humandesign.engine.analysis import topology_dict

    state = state_from_topology(topology_dict(topo))
    svg = render_svg(state, prefix="t1", title="Ayşe <test>")
    assert svg.count("data-half=") == 72
    assert len(re.findall(r'class="bg-gate[ "]', svg)) == 64
    assert svg.count("data-center=") == 9
    assert '<title id="t1-title">Ayşe &lt;test&gt;</title>' in svg
    assert 'class="bg-channel is-defined" data-channel="20-34"' in svg
    assert re.search(r'class="bg-gate c1-d c2-p is-active" data-gate="34"', svg)
    assert re.search(r'class="bg-gate c1-p is-active" data-gate="20"', svg)
    assert 'class="bg-center is-defined" data-center="sacral"' in svg
    assert 'class="bg-center is-undefined" data-center="g"' in svg
    assert 'class="bg-center is-open" data-center="head"' in svg
    assert "style=" not in svg  # strict CSP: no inline styles


def test_svg_rejects_unsafe_prefix():
    with pytest.raises(ValueError, match="Invalid SVG id prefix"):
        render_svg(prefix='x" onload="alert(1)')


@pytest.mark.django_db
def test_dev_page_is_debug_only(client, settings):
    assert client.get("/dev/bodygraph/").status_code == 404
    settings.DEBUG = True
    response = client.get("/dev/bodygraph/")
    assert response.status_code == 200
    assert 'id="bodygraph-states"' in response.content.decode()

import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import pytest

from cosmocritica.modules.astrology.engine import compute_natal
from cosmocritica.modules.astrology.wheel import geometry as G
from cosmocritica.modules.astrology.wheel.svg import BODY_GLYPHS, SIGN_GLYPHS, render_wheel

NS = {"svg": "http://www.w3.org/2000/svg"}
BIRTH = datetime(2024, 1, 1, 12, tzinfo=UTC)
ISTANBUL = (41.0082, 28.9784)


@pytest.fixture(scope="module")
def chart(provider):
    return compute_natal(provider, BIRTH, *ISTANBUL)


@pytest.fixture(scope="module")
def chart_no_time(provider):
    return compute_natal(provider, BIRTH, *ISTANBUL, time_known=False)


def parse(svg: str) -> ET.Element:
    return ET.fromstring(svg)


def by_class(root: ET.Element, css: str) -> list[ET.Element]:
    return [el for el in root.iter() if css in (el.get("class") or "").split()]


def test_wheel_is_valid_svg_without_inline_styles(chart):
    svg = render_wheel(chart, title="Ayşe", prefix="t1")
    root = parse(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.get("viewBox") == "0 0 600 600"
    assert root.get("aria-labelledby") == "t1-title"
    assert root.find("svg:title", NS).text == "Ayşe"
    assert "style=" not in svg
    assert "<script" not in svg


def test_wheel_draws_signs_houses_axes_and_bodies(chart):
    root = parse(render_wheel(chart))
    assert len(by_class(root, "wh-sign")) == 12
    assert {el.text for el in by_class(root, "wh-sign-glyph")} == set(SIGN_GLYPHS.values())
    assert len(by_class(root, "wh-cusp")) == 12
    assert [el.text for el in by_class(root, "wh-axis-label")] == ["ASC", "DSC", "MC", "IC"]
    bodies = by_class(root, "wh-body")
    assert [b.get("data-body") for b in bodies] == list(chart["bodies"])
    assert {el.text for el in by_class(root, "wh-glyph")} <= set(BODY_GLYPHS.values())


def test_ascendant_is_drawn_on_the_left(chart):
    root = parse(render_wheel(chart))
    asc = next(el for el in by_class(root, "wh-axis") if el.get("data-angle") == "asc")
    assert float(asc.get("x2")) == pytest.approx(G.CENTER - G.R_OUTER, abs=0.01)
    assert float(asc.get("y2")) == pytest.approx(G.CENTER, abs=0.01)


def test_retrograde_bodies_are_marked(chart):
    root = parse(render_wheel(chart))
    degrees = {
        b.get("data-body"): next(t.text for t in b if "wh-degree" in (t.get("class") or ""))
        for b in by_class(root, "wh-body")
    }
    for key, body in chart["bodies"].items():
        assert degrees[key].endswith("℞") == body["retrograde"]


def test_aspect_lines_major_by_default_minor_on_request(chart):
    majors = [a for a in chart["aspects"] if a["major"] and a["aspect"] != "conjunction"]
    minors = [a for a in chart["aspects"] if not a["major"]]
    root = parse(render_wheel(chart))
    assert len(by_class(root, "wh-aspect")) == len(majors)
    root = parse(render_wheel(chart, show_minor=True))
    assert len(by_class(root, "wh-aspect")) == len(majors) + len(minors)
    tones = {el.get("data-aspect"): el.get("class") for el in by_class(root, "wh-aspect")}
    if "trine" in tones:
        assert "wh-aspect--soft" in tones["trine"]
    if "square" in tones:
        assert "wh-aspect--hard" in tones["square"]


def test_names_and_titles_are_escaped(chart):
    svg = render_wheel(chart, title="<b>&", names={"aries": "Koç <x>"}, body_titles={"sun": 'Güneş "a"'})
    root = parse(svg)
    assert root.find("svg:title", NS).text == "<b>&"
    assert "<x>" not in svg
    assert "<b>" not in svg


def test_without_birth_time_there_are_no_houses_or_axes(chart_no_time):
    root = parse(render_wheel(chart_no_time))
    assert by_class(root, "wh-cusp") == []
    assert by_class(root, "wh-axis") == []
    assert len(by_class(root, "wh-body")) == len(chart_no_time["bodies"])
    # 0° Aries sits on the left when there is no Ascendant.
    aries = by_class(root, "wh-sign")[0]
    assert aries.get("data-sign") == "aries"
    assert aries.get("d").startswith(f"M{G.xy(G.R_OUTER, 0, 0)}")


def test_invalid_prefix_is_rejected(chart):
    with pytest.raises(ValueError, match="prefix"):
        render_wheel(chart, prefix='x" onload="alert(1)')

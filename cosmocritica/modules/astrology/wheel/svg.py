"""Natal chart wheel as SVG, built from a stored ``engine.compute_natal`` result.

Like the bodygraph: complete without JavaScript, colours only from CSS custom
properties (``--cc-wheel-*``) through classes, no inline styles, so the strict CSP
holds. Glyphs are Unicode symbols with a text-presentation selector, so the
zodiac signs are not drawn as emoji.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from html import escape

from ..engine.data.aspects import TONE
from ..engine.data.signs import ELEMENT, SIGNS
from . import geometry as G

_PREFIX = re.compile(r"^[a-zA-Z][\w-]{0,40}$")
_TEXT = "\ufe0e"  # variation selector-15: text presentation, never emoji

SIGN_GLYPHS = dict(zip(SIGNS, (chr(c) + _TEXT for c in range(0x2648, 0x2654)), strict=True))
BODY_GLYPHS = {
    key: glyph + _TEXT
    for key, glyph in {
        "sun": "☉",
        "moon": "☽",
        "mercury": "☿",
        "venus": "♀",
        "mars": "♂",
        "jupiter": "♃",
        "saturn": "♄",
        "uranus": "♅",
        "neptune": "♆",
        "pluto": "♇",
        "north_node": "☊",
        "south_node": "☋",
        "chiron": "⚷",
        "lilith": "⚸",
    }.items()
}
#: Line colour per aspect; the conjunction is not drawn and minors fall back to "minor".
ASPECT_TONE = {key: tone for key, tone in TONE.items() if tone != "blend"}
AXES = (("asc", "ASC"), ("dsc", "DSC"), ("mc", "MC"), ("ic", "IC"))


def _orb_class(orb: float) -> str:
    if orb < 2.0:
        return " is-tight"
    if orb > 5.0:
        return " is-wide"
    return ""


def _ticks(reference: float) -> list[str]:
    """One path per tick length; each degree gets the longest tick that divides it."""
    segments: dict[int, list[str]] = {step: [] for step in G.TICK_LENGTH}
    for degree in range(360):
        step = 10 if degree % 10 == 0 else 5 if degree % 5 == 0 else 1
        inner = G.R_ZODIAC - G.TICK_LENGTH[step]
        segments[step].append(f"M{G.xy(G.R_ZODIAC, degree, reference)}L{G.xy(inner, degree, reference)}")
    return [f'<path class="wh-tick wh-tick--{step}" d="{"".join(d)}"/>' for step, d in segments.items()]


def _line(css: str, r1: float, r2: float, lon: float, reference: float, attrs: str = "") -> str:
    x1, y1 = G.point(r1, lon, reference)
    x2, y2 = G.point(r2, lon, reference)
    return f'<line class="{css}"{attrs} x1="{G.fmt(x1)}" y1="{G.fmt(y1)}" x2="{G.fmt(x2)}" y2="{G.fmt(y2)}"/>'


def render_wheel(
    chart: dict,
    *,
    outer: dict | None = None,
    aspects: list[dict] | None = None,
    a_side: str = "inner",
    prefix: str = "wheel",
    title: str = "",
    names: Mapping[str, str] | None = None,
    body_titles: Mapping[str, str] | None = None,
    outer_titles: Mapping[str, str] | None = None,
    show_minor: bool = False,
    css_class: str = "",
) -> str:
    """SVG markup for a natal chart, or a bi-wheel when ``outer`` is given.

    ``chart`` supplies the houses, angles and the inner ring of bodies. ``outer`` is any
    dict with ``bodies`` (transits, a second person's chart) drawn in an outer ring.
    ``aspects`` defaults to the chart's own; for a bi-wheel pass the cross aspects and
    say which ring their ``a`` points belong to (``a_side``). ``names`` maps keys to
    display names, ``body_titles`` / ``outer_titles`` give each body's tooltip.
    """
    if not _PREFIX.match(prefix):
        raise ValueError(f"Invalid SVG id prefix: {prefix!r}")
    if a_side not in ("inner", "outer"):
        raise ValueError(f"a_side must be 'inner' or 'outer', not {a_side!r}")
    names = names or {}
    layout = G.BI if outer else G.SINGLE
    angles = chart.get("angles")
    houses = chart.get("houses")
    ref = angles["asc"]["lon"] if angles else 0.0
    variant = " wheel--bi" if outer else ""

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(map(str, G.VIEWBOX))}" '
        f'class="wheel{variant} {escape(css_class)}" role="img" aria-labelledby="{prefix}-title" '
        f'data-wheel="" id="{prefix}">',
        f'<title id="{prefix}-title">{escape(title or "Natal chart")}</title>',
        '<g class="wh-zodiac">',
    ]
    for i, sign in enumerate(SIGNS):
        element = ELEMENT[sign]
        out.append(
            f'<path class="wh-sign el-{element}" data-sign="{sign}" '
            f'd="{G.sector_path(30.0 * i, 30.0 * (i + 1), G.R_OUTER, G.R_ZODIAC, ref)}">'
            f"<title>{escape(names.get(sign, sign))}</title></path>"
        )
        x, y = G.point(G.R_SIGN_GLYPH, 30.0 * i + 15.0, ref)
        out.append(
            f'<text class="wh-sign-glyph el-{element}" x="{G.fmt(x)}" y="{G.fmt(y)}" dy="0.35em" '
            f'aria-hidden="true">{SIGN_GLYPHS[sign]}</text>'
        )
    out.append("</g>")
    out.append(_circle("wh-ring", layout.inner) + f'<g class="wh-ticks">{"".join(_ticks(ref))}</g>')
    if layout.separator:
        out.append(_circle("wh-ring wh-ring--separator", layout.separator))

    if houses:
        cusps = [c["lon"] for c in houses["cusps"]]
        out.append('<g class="wh-houses">')
        for i, cusp in enumerate(cusps):
            nxt = cusps[(i + 1) % 12]
            middle = cusp + ((nxt - cusp) % 360.0) / 2
            x, y = G.point(layout.house_number, middle, ref)
            out.append(
                _line("wh-cusp", layout.inner, G.R_ZODIAC, cusp, ref, f' data-house="{i + 1}"')
                + f'<text class="wh-house-number" x="{G.fmt(x)}" y="{G.fmt(y)}" dy="0.35em">{i + 1}</text>'
            )
        out.append("</g>")

    rings = {"inner": chart, "outer": outer or chart}
    b_side = "outer" if outer and a_side == "inner" else "inner" if outer else a_side
    out.append('<g class="wh-aspects">')
    for aspect in chart.get("aspects", []) if aspects is None else aspects:
        if aspect["aspect"] == "conjunction" or not (aspect["major"] or show_minor):
            continue
        a = _aspect_lon(rings[a_side], aspect["a"])
        b = _aspect_lon(rings[b_side], aspect["b"])
        if a is None or b is None:
            continue
        tone = ASPECT_TONE.get(aspect["aspect"], "minor")
        x1, y1 = G.point(layout.inner, a, ref)
        x2, y2 = G.point(layout.inner, b, ref)
        label = (
            f"{names.get(aspect['a'], aspect['a'])} – {names.get(aspect['b'], aspect['b'])}: "
            f"{names.get(aspect['aspect'], aspect['aspect'])}"
        )
        out.append(
            f'<line class="wh-aspect wh-aspect--{tone}{_orb_class(aspect["orb"])}" '
            f'data-aspect="{aspect["aspect"]}" data-a="{aspect["a"]}" data-b="{aspect["b"]}" '
            f'x1="{G.fmt(x1)}" y1="{G.fmt(y1)}" x2="{G.fmt(x2)}" y2="{G.fmt(y2)}">'
            f"<title>{escape(label)}</title></line>"
        )
    out.append("</g>")

    if angles:
        out.append('<g class="wh-axes">')
        for key, label in AXES:
            lon = angles[key]["lon"]
            lx, ly = G.point(G.R_AXIS_LABEL, lon, ref)
            out.append(
                _line("wh-axis", layout.inner, G.R_OUTER, lon, ref, f' data-angle="{key}"')
                + f'<text class="wh-axis-label" x="{G.fmt(lx)}" y="{G.fmt(ly)}" dy="0.35em">{label}</text>'
            )
        out.append("</g>")

    out += _bodies(chart["bodies"], layout.rings[0], ref, names, body_titles or {}, "inner" if outer else "")
    if outer:
        out += _bodies(outer["bodies"], layout.rings[1], ref, names, outer_titles or {}, "outer")
    out.append("</svg>")
    return "".join(out)


def _circle(css: str, radius: float) -> str:
    return f'<circle class="{css}" cx="{G.fmt(G.CENTER)}" cy="{G.fmt(G.CENTER)}" r="{G.fmt(radius)}"/>'


def _bodies(
    bodies: dict[str, dict],
    ring: G.Ring,
    ref: float,
    names: Mapping[str, str],
    titles: Mapping[str, str],
    side: str,
) -> list[str]:
    display = G.spread({key: body["lon"] for key, body in bodies.items()})
    modifier = f" wh-body--{side}" if side else ""
    ring_attr = f' data-ring="{side}"' if side else ""
    out = [f'<g class="wh-bodies{modifier}">']
    for key, body in bodies.items():
        lon, shown = body["lon"], display[key]
        marker_end = ring.edge - ring.marker
        mx, my = G.point(marker_end, lon, ref)
        lx, ly = G.point(ring.glyph + 12, shown, ref)
        gx, gy = G.point(ring.glyph, shown, ref)
        dx, dy = G.point(ring.degree, shown, ref)
        degree = f"{int(body['degree'])}°" + ("℞" if body.get("retrograde") else "")
        tooltip = escape(titles.get(key, names.get(key, key)))
        out.append(
            f'<g class="wh-body{modifier}" data-body="{key}"{ring_attr}><title>{tooltip}</title>'
            + _line("wh-marker", ring.edge, marker_end, lon, ref)
            + f'<line class="wh-leader" x1="{G.fmt(mx)}" y1="{G.fmt(my)}" x2="{G.fmt(lx)}" y2="{G.fmt(ly)}"/>'
            f'<text class="wh-glyph" x="{G.fmt(gx)}" y="{G.fmt(gy)}" dy="0.35em">{BODY_GLYPHS.get(key, key[:2])}</text>'
            f'<text class="wh-degree" x="{G.fmt(dx)}" y="{G.fmt(dy)}" dy="0.35em">{degree}</text></g>'
        )
    out.append("</g>")
    return out


def _aspect_lon(chart: dict, key: str) -> float | None:
    if key in chart["bodies"]:
        return chart["bodies"][key]["lon"]
    angles = chart.get("angles") or {}
    return angles[key]["lon"] if key in angles else None

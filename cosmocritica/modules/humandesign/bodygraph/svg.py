"""Server-side bodygraph SVG.

The markup is complete without JavaScript (state applied as classes, colours from
CSS custom properties — no inline styles, so the strict CSP holds). The same
classes are toggled client-side by ``frontend/ts/bodygraph/apply.ts``, which only
needs the ``data-gate`` / ``data-half`` / ``data-center`` / ``data-channel`` hooks.
"""

from __future__ import annotations

import re
from html import escape

from ..engine.data.centers import CENTERS
from ..engine.graph import channel_index
from .geometry import BADGE_RADIUS, GATE_POSITIONS, VIEWBOX, center_path, halves
from .state import CENTER_STATES, empty_state

_PREFIX = re.compile(r"^[a-zA-Z][\w-]{0,40}$")


def _token_classes(tokens: list[str]) -> str:
    classes = [f"c{i + 1}-{t}" for i, t in enumerate(tokens[:2])]
    if tokens:
        classes.append("is-active")
    return " ".join(classes)


def render_svg(
    state: dict | None = None,
    *,
    prefix: str = "bg",
    title: str = "Bodygraph",
    css_class: str = "",
) -> str:
    if not _PREFIX.match(prefix):
        raise ValueError(f"Invalid SVG id prefix: {prefix!r}")
    state = state or empty_state()
    gates: dict[str, list[str]] = state.get("gates", {})
    centers: dict[str, str] = state.get("centers", {})
    defined = set(state.get("channels", []))

    halves_by_channel: dict[str, list] = {}
    for half in halves():
        halves_by_channel.setdefault(half.channel, []).append(half)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(map(str, VIEWBOX))}" '
        f'class="bodygraph {escape(css_class)}" role="img" aria-labelledby="{prefix}-title" '
        f'data-bodygraph id="{prefix}">',
        f'<title id="{prefix}-title">{escape(title)}</title>',
        '<g class="bg-channels">',
    ]
    for ch in channel_index():
        cls = "bg-channel is-defined" if ch.key in defined else "bg-channel"
        out.append(f'<g class="{cls}" data-channel="{ch.key}">')
        for half in halves_by_channel[ch.key]:
            tok = _token_classes(gates.get(str(half.gate), []))
            out.append(
                f'<g class="bg-half {tok}" data-half="{half.key}" data-gate="{half.gate}">'
                f'<path class="bg-half__base" d="{half.d}"/>'
                f'<path class="bg-half__a" d="{half.d}"/>'
                f'<path class="bg-half__b" d="{half.d}"/></g>'
            )
        out.append("</g>")
    out.append('</g><g class="bg-centers">')
    for center in CENTERS:
        st = centers.get(center, "open")
        st = st if st in CENTER_STATES else "open"
        out.append(f'<path class="bg-center is-{st}" data-center="{center}" d="{center_path(center)}"/>')
    out.append('</g><g class="bg-gates">')
    for gate in sorted(GATE_POSITIONS):
        x, y = GATE_POSITIONS[gate][1]
        tok = _token_classes(gates.get(str(gate), []))
        out.append(
            f'<g class="bg-gate {tok}" data-gate="{gate}" transform="translate({x:g} {y:g})">'
            f'<circle r="{BADGE_RADIUS:g}"/><text dy="0.35em">{gate}</text></g>'
        )
    out.append("</g></svg>")
    return "".join(out)

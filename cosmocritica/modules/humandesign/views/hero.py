"""Home-page hero: today's sky as a bodygraph, and a short form that turns it into yours."""

from __future__ import annotations

from datetime import datetime

from .. import labels as L
from ..forms import PersonalChartForm
from ..kb_sections import gate_line_url, kb_url
from ..transit import current_transit


def transit_rows(data: dict) -> list[dict]:
    return [
        {
            "label": str(L.PLANETS[a["body"]]),
            "symbol": L.PLANETS[a["body"]].symbol,
            "url": kb_url("planet", a["body"]),
            "gate_line": f"{a['gate']}.{a['line']}",
            "gate_url": gate_line_url(a["gate"], a["line"]),
        }
        for a in data["activations"]
    ]


def hero_context(request) -> dict:
    """Registry hook (``ModuleDescriptor.hero_context``)."""
    transit = current_transit()
    return {
        "form": PersonalChartForm(),
        "transit": transit,
        "transit_at": datetime.fromisoformat(transit["at_utc"]),
        "transit_rows": transit_rows(transit),
    }

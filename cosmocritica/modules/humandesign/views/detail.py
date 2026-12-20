"""Chart pages (called by the platform's ``/harita/<uuid>/`` dispatcher) and the module's landing page."""

from __future__ import annotations

from django.shortcuts import render

from cosmocritica.core.registry import registry

from .. import presenters, services
from ..bodygraph.demo import personal_state


def chart_detail(request, chart):
    """Registry hook: render one Human Design chart (ownership was checked by the dispatcher)."""
    pairs = services.chart_designs(chart)
    context = {
        "chart": chart,
        "members": [m for m, _d in pairs],
        "is_own": getattr(request, "chart_is_own", False),
        **presenters.chart_context(chart, pairs),
    }
    return render(request, f"humandesign/chart_{chart.kind}.html", context)


def index(request):
    descriptor = registry.get(services.MODULE)
    # A fixed sample (no ephemeris) drawn as line art for the page's illustration.
    return render(
        request, "humandesign/index.html", {"module": descriptor, "sample_bodygraph": personal_state()}
    )

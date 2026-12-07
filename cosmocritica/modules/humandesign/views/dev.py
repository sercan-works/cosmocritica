from django.conf import settings
from django.http import Http404
from django.shortcuts import render

from ..bodygraph import demo


def dev_bodygraph(request):
    """Debug-only playground for the bodygraph renderer and applyState transitions."""
    if not settings.DEBUG:
        raise Http404
    states = {
        "personal": demo.personal_state(),
        "composite": demo.composite_state(),
        "transit": demo.transit_state(),
    }
    try:
        from datetime import UTC, datetime

        from cosmocritica.core.ephemeris import get_provider

        from ..bodygraph.state import state_from_topology
        from ..engine import compute_transit

        states["live-transit"] = state_from_topology(compute_transit(get_provider(), datetime.now(UTC)))
    except Exception:
        pass
    return render(request, "humandesign/dev/bodygraph.html", {"states": states})

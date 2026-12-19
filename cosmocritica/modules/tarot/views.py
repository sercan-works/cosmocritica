"""Tarot pages."""

from __future__ import annotations

from django.http import Http404
from django.shortcuts import render

from cosmocritica.core.registry import registry

MODULE = "tarot"


def index(request):
    return render(request, "tarot/index.html", {"module": registry.get(MODULE)})


def chart_detail(request, chart):
    """Registry hook: render one reading (ownership was checked by the dispatcher)."""
    raise Http404  # the reading page arrives with the reading flow

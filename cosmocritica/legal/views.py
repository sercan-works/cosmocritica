from django.http import Http404
from django.shortcuts import render

from .models import SLUG_KINDS
from .services import current_document


def document(request, slug):
    kind = SLUG_KINDS.get(slug)
    doc = current_document(kind) if kind else None
    if doc is None:
        raise Http404
    return render(request, "legal/document.html", {"document": doc})

"""Human Design pages for /sitemap.xml: the knowledge base. Only published entries are listed;
drafts and texts under review answer with ``noindex``."""

from __future__ import annotations

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from cosmocritica.kb.models import KBStatus

from .kb_sections import SECTIONS


class KBListsSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self) -> list[str]:
        return ["humandesign:kb-index", *(f"humandesign:kb-{key}-list" for key in SECTIONS)]

    def location(self, item: str) -> str:
        return reverse(item)


class KBEntriesSitemap(Sitemap):
    changefreq = "monthly"
    priority = 0.5

    def items(self) -> list:
        entries = []
        for spec in SECTIONS.values():
            entries += spec.model.objects.filter(status=KBStatus.PUBLISHED).order_by("order", "pk")
        return entries

    def lastmod(self, obj):
        return obj.updated_at


def sitemaps() -> dict[str, Sitemap]:
    return {"kb": KBListsSitemap(), "kb-entries": KBEntriesSitemap()}

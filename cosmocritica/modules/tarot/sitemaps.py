"""Tarot pages for /sitemap.xml: the card library. Only published cards are listed; cards
whose text is in draft or under review answer with ``noindex``."""

from __future__ import annotations

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from cosmocritica.kb.models import KBStatus

from .models import TarotCard


class LibrarySitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self) -> list[str]:
        return ["tarot:cards"]

    def location(self, item: str) -> str:
        return reverse(item)


class CardsSitemap(Sitemap):
    changefreq = "monthly"
    priority = 0.5

    def items(self):
        return TarotCard.objects.filter(status=KBStatus.PUBLISHED).order_by("order")

    def lastmod(self, obj):
        return obj.updated_at


def sitemaps() -> dict[str, Sitemap]:
    return {"library": LibrarySitemap(), "cards": CardsSitemap()}

"""Tarot knowledge base. Readings themselves are ``charts.Chart`` rows (no people).

Rows and their structural columns come from the engine through
``kb_structure.sync_structure()`` after every ``migrate``; texts are seeded from
``kb_data/*.yaml`` (``seed_tarot_kb``) or written in the admin.
"""

from __future__ import annotations

from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from cosmocritica.kb.models import KBEntry, KBText

from . import labels as L


def _choices(vocabulary: dict) -> list[tuple[str, str]]:
    return [(key, term.label) for key, term in vocabulary.items()]


class TarotCard(KBEntry):
    """One card's own page: ``/tarot/kartlar/<slug>/`` (symbolism, keywords)."""

    arcana = models.CharField(_("arkana"), max_length=5, choices=_choices(L.ARCANA), editable=False)
    suit = models.CharField(_("takım"), max_length=10, choices=_choices(L.SUITS), blank=True, editable=False)
    number = models.PositiveSmallIntegerField(_("numara"), editable=False)
    element = models.CharField(
        _("element"), max_length=5, choices=_choices(L.ELEMENTS), blank=True, editable=False
    )
    #: Golden Dawn correspondence of a major card: ``sign:aries``, ``planet:mercury``, ``element:air``.
    astro = models.CharField(_("astrolojik karşılık"), max_length=24, blank=True, editable=False)
    upright_keywords = models.TextField(
        _("düz anahtar kelimeler"), blank=True, help_text=_("Her satır bir anahtar kelime.")
    )
    reversed_keywords = models.TextField(
        _("ters anahtar kelimeler"), blank=True, help_text=_("Her satır bir anahtar kelime.")
    )

    class Meta(KBEntry.Meta):
        verbose_name = _("tarot kartı")
        verbose_name_plural = _("tarot kartları")

    def get_absolute_url(self) -> str:
        return reverse("tarot:card", args=[self.slug])

    @staticmethod
    def _lines(value: str) -> list[str]:
        return [line.strip() for line in value.splitlines() if line.strip()]

    @property
    def upright_keyword_list(self) -> list[str]:
        return self._lines(self.upright_keywords)

    @property
    def reversed_keyword_list(self) -> list[str]:
        return self._lines(self.reversed_keywords)


class TextKind(models.TextChoices):
    READING = "reading", _("Kart · konu · yön")
    SPREAD = "spread", _("Açılım")
    POSITION = "position", _("Pozisyon")
    PATTERN = "pattern", _("Açılım deseni")


class TarotText(KBText):
    """One text a reading shows: a card for a topic and orientation, a spread, a position, a pattern.

    ``key`` is built by ``kb_keys``; the structural columns repeat its parts for the admin's filters.
    """

    key = models.CharField(_("anahtar"), max_length=60, unique=True, editable=False)
    kind = models.CharField(_("tür"), max_length=10, choices=TextKind, editable=False, db_index=True)
    card = models.CharField(_("kart"), max_length=12, blank=True, editable=False)
    topic = models.CharField(_("konu"), max_length=8, choices=_choices(L.TOPICS), blank=True, editable=False)
    orientation = models.CharField(
        _("yön"), max_length=8, choices=_choices(L.ORIENTATIONS), blank=True, editable=False
    )
    spread = models.CharField(
        _("açılım"), max_length=12, choices=_choices(L.SPREADS), blank=True, editable=False
    )
    position = models.CharField(_("pozisyon"), max_length=16, blank=True, editable=False)
    order = models.PositiveIntegerField(_("sıra"), default=0, editable=False)

    class Meta:
        ordering = ["order", "key"]
        verbose_name = _("tarot metni")
        verbose_name_plural = _("tarot metinleri")

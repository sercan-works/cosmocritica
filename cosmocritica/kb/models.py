"""Abstract knowledge-base entries shared by every module (Human Design, astrology…).

Structural facts (which centre a gate sits in, which gates form a channel…) come
from the module's pure engine data and are synced on every ``migrate``; texts are
written in the admin or seeded from YAML. ``key`` and ``slug`` derive from the
engine key and never change, so chart pages can link to KB pages without a query.
"""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

#: Translatable text columns of every entry (registered with modeltranslation per model).
TEXT_FIELDS = ("title", "keynote", "summary", "body_md")
ENTRY_TEXT_FIELDS = (*TEXT_FIELDS, "seo_description")


class KBStatus(models.TextChoices):
    DRAFT = "draft", _("Taslak")
    REVIEW = "review", _("İncelemede")
    PUBLISHED = "published", _("Yayında")


class KBQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=KBStatus.PUBLISHED)


class KBText(models.Model):
    """A block of owner-written text (Markdown, rendered and sanitised at display time)."""

    title = models.CharField(_("başlık"), max_length=200)
    keynote = models.CharField(_("anahtar cümle"), max_length=300, blank=True)
    summary = models.TextField(_("özet"), blank=True)
    body_md = models.TextField(_("metin (Markdown)"), blank=True)
    status = models.CharField(_("durum"), max_length=10, choices=KBStatus, default=KBStatus.DRAFT)
    #: Hash of the seeded text; differs from the live text once an editor changed it in the admin.
    source_hash = models.CharField(max_length=64, blank=True, editable=False)
    updated_at = models.DateTimeField(_("güncellendi"), auto_now=True)

    objects = KBQuerySet.as_manager()

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.title

    @property
    def is_published(self) -> bool:
        return self.status == KBStatus.PUBLISHED

    @property
    def has_text(self) -> bool:
        return bool(self.summary or self.body_md)


class KBEntry(KBText):
    """A KB page of its own: ``/…/bilgi-bankasi/<section>/<slug>/``."""

    key = models.CharField(_("anahtar"), max_length=40, unique=True, editable=False)
    slug = models.SlugField(_("kısa ad"), max_length=80, unique=True, editable=False)
    seo_description = models.CharField(_("arama motoru açıklaması"), max_length=300, blank=True)
    order = models.PositiveIntegerField(_("sıra"), default=0)

    class Meta:
        abstract = True
        ordering = ["order", "key"]

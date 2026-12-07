"""The active theme, cached; falls back to the default preset when none is saved."""

from __future__ import annotations

from dataclasses import dataclass

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.urls import reverse

from . import tokens as T
from .models import SiteTheme

CACHE_KEY = "theming:active:v1"


@dataclass(frozen=True)
class ActiveTheme:
    slug: str
    version: int
    color_scheme: str
    background_effect: str
    font_display: str
    font_body: str

    @property
    def css_url(self) -> str:
        return reverse("theming:css", kwargs={"slug": self.slug, "version": self.version})

    @property
    def body_class(self) -> str:
        return f"theme-{self.slug} scheme-{self.color_scheme} fx-{self.background_effect}"


def _fallback() -> ActiveTheme:
    p = T.PRESETS[T.DEFAULT_PRESET]
    return ActiveTheme(
        T.DEFAULT_PRESET, 0, p["color_scheme"], p["background_effect"], p["font_display"], p["font_body"]
    )


def active_theme() -> ActiveTheme:
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached
    theme = SiteTheme.objects.filter(is_active=True).first()
    result = (
        ActiveTheme(
            theme.slug,
            theme.version,
            theme.color_scheme,
            theme.background_effect,
            theme.font_display,
            theme.font_body,
        )
        if theme
        else _fallback()
    )
    cache.set(CACHE_KEY, result, 3600)
    return result


def css_for(slug: str) -> tuple[str, int] | None:
    """(css, version) for a saved theme, or a preset that hasn't been saved yet (version 0)."""
    theme = SiteTheme.objects.filter(slug=slug).first()
    if theme is not None:
        return theme.css(), theme.version
    if slug in T.PRESETS:
        return T.preset_css(slug), 0
    return None


@receiver(post_save, sender=SiteTheme)
@receiver(post_delete, sender=SiteTheme)
def _invalidate(**kwargs) -> None:
    cache.delete(CACHE_KEY)

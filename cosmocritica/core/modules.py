"""Runtime module switches, cached (they're read on every request for navigation)."""

from __future__ import annotations

import functools

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.http import Http404

from .models import ModuleSetting

CACHE_KEY = "core:module-settings:v1"


def module_settings() -> dict[str, dict]:
    data = cache.get(CACHE_KEY)
    if data is None:
        data = {
            row["slug"]: row
            for row in ModuleSetting.objects.values(
                "slug", "enabled", "show_in_nav", "nav_order", "owns_hero"
            )
        }
        cache.set(CACHE_KEY, data, 600)
    return data


def is_enabled(slug: str) -> bool:
    """Unknown/unconfigured modules default to enabled; registry membership is checked separately."""
    return module_settings().get(slug, {}).get("enabled", True)


def nav_modules() -> list:
    from .registry import registry

    settings_map = module_settings()
    return [m for m in registry.enabled() if settings_map.get(m.slug, {}).get("show_in_nav", True)]


def hero_module() -> str | None:
    return next(
        (slug for slug, row in module_settings().items() if row["owns_hero"] and row["enabled"]), None
    )


def hero_descriptor():
    """The module whose hero the home page shows: the owner's pick, else the first that has one."""
    from .registry import registry

    candidates = [m for m in registry.enabled() if m.hero_template]
    chosen = hero_module()
    return next((m for m in candidates if m.slug == chosen), candidates[0] if candidates else None)


def module_enabled(slug: str):
    """View decorator: 404 while the owner has the module switched off."""

    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            if not is_enabled(slug):
                raise Http404
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def sync_module_settings() -> int:
    """Create a settings row for every registered module that lacks one."""
    from .registry import registry

    existing = set(ModuleSetting.objects.values_list("slug", flat=True))
    created = 0
    for descriptor in registry.all():
        if descriptor.slug not in existing:
            ModuleSetting.objects.create(slug=descriptor.slug, nav_order=descriptor.order)
            created += 1
    if created:
        cache.delete(CACHE_KEY)
    return created


@receiver(post_save, sender=ModuleSetting)
@receiver(post_delete, sender=ModuleSetting)
def _invalidate(**kwargs) -> None:
    cache.delete(CACHE_KEY)

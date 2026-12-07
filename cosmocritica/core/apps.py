from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CoreConfig(AppConfig):
    name = "cosmocritica.core"
    label = "core"
    verbose_name = "Platform"

    def ready(self) -> None:
        from . import checks, modules  # noqa: F401  (system checks, cache-invalidation signals)

        post_migrate.connect(_sync_modules, sender=self)


def _sync_modules(**kwargs) -> None:
    from .modules import sync_module_settings

    sync_module_settings()

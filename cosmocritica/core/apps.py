from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CoreConfig(AppConfig):
    name = "cosmocritica.core"
    label = "core"
    verbose_name = "Platform"

    def ready(self) -> None:
        from . import checks, modules  # noqa: F401  (system checks, cache-invalidation signals)

        post_migrate.connect(_sync_modules, sender=self)
        post_migrate.connect(_sync_site, dispatch_uid="core-sync-site")


def _sync_modules(**kwargs) -> None:
    from .modules import sync_module_settings

    sync_module_settings()


def _sync_site(app_config, **kwargs) -> None:
    """Keep the sites framework row (used in allauth e-mails) in step with the settings."""
    if app_config.label != "sites":
        return
    from django.conf import settings
    from django.contrib.sites.models import Site

    Site.objects.update_or_create(
        pk=settings.SITE_ID, defaults={"domain": settings.COSMO_SITE_DOMAIN, "name": settings.COSMO_SITE_NAME}
    )

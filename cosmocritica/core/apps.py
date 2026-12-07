from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "cosmocritica.core"
    label = "core"
    verbose_name = "Platform"

    def ready(self) -> None:
        from . import checks  # noqa: F401  (registers system checks)

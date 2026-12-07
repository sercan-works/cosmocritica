from django.apps import AppConfig


class ThemingConfig(AppConfig):
    name = "cosmocritica.theming"
    label = "theming"
    verbose_name = "Tema"

    def ready(self) -> None:
        from . import services  # noqa: F401  (cache invalidation)

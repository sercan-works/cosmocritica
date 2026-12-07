from django.apps import AppConfig


class LegalConfig(AppConfig):
    name = "cosmocritica.legal"
    label = "legal"
    verbose_name = "KVKK ve hukuki metinler"

    def ready(self) -> None:
        from . import services  # noqa: F401  (cache invalidation signals)

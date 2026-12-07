from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "cosmocritica.accounts"
    label = "accounts"
    verbose_name = "Hesaplar"

    def ready(self) -> None:
        from . import signals  # noqa: F401

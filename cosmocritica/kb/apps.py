from django.apps import AppConfig


class KnowledgeBaseConfig(AppConfig):
    """Shared knowledge-base building blocks; each module owns its own KB tables."""

    name = "cosmocritica.kb"
    label = "kb"
    verbose_name = "Bilgi bankası altyapısı"

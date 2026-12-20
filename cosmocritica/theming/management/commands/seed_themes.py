"""Create the preset themes (idempotent) and activate the default if none is active."""

from django.core.management.base import BaseCommand
from django.db import transaction

from cosmocritica.theming.models import SiteTheme
from cosmocritica.theming.tokens import DEFAULT_PRESET, PRESETS


class Command(BaseCommand):
    help = "Seed preset site themes (Ay Işığı, Kozmik Altın, Mor Nebula, Mistik Kâğıt)."

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        for slug in PRESETS:
            if not SiteTheme.objects.filter(slug=slug).exists():
                theme = SiteTheme.from_preset(slug)
                theme.is_preset = True
                theme.save()
                created += 1
        if not SiteTheme.objects.filter(is_active=True).exists():
            theme = SiteTheme.objects.get(slug=DEFAULT_PRESET)
            theme.is_active = True
            theme.save()
        active = SiteTheme.objects.get(is_active=True)
        self.stdout.write(self.style.SUCCESS(f"Themes created: {created}; active: {active.name}"))

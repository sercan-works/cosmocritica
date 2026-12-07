from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import translation

from cosmocritica.modules.humandesign.kb_structure import sync_structure


class Command(BaseCommand):
    help = "Human Design bilgi bankasının yapısını motor verisiyle eşitler (metinlere dokunmaz)."

    def handle(self, *args, **options):
        with translation.override(settings.LANGUAGE_CODE):
            report = sync_structure()
        self.stdout.write(self.style.SUCCESS(f"Yapı: {report}"))

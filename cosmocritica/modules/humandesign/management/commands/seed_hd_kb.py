from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import translation

from cosmocritica.modules.humandesign.kb_content import seed_content
from cosmocritica.modules.humandesign.kb_structure import sync_structure


class Command(BaseCommand):
    help = (
        "Human Design bilgi bankası: yapıyı motor verisiyle eşitler, kb_data/*.yaml metinlerini yazar. "
        "Admin'de düzenlenmiş kayıtlar atlanır (--force ile üzerine yazılır)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--structure-only", action="store_true", help="Yalnızca yapıyı eşitle.")
        parser.add_argument(
            "--force", action="store_true", help="Editörün değiştirdiği metinlerin de üzerine yaz."
        )

    def handle(self, *args, **options):
        with translation.override(settings.LANGUAGE_CODE):
            report = sync_structure()
        self.stdout.write(self.style.SUCCESS(f"Yapı: {report}"))
        if options["structure_only"]:
            return
        content = seed_content(force=options["force"])
        self.stdout.write(self.style.SUCCESS(f"Metin: {content}"))
        for label in content.conflicts:
            self.stdout.write(self.style.WARNING(f"  atlandı (admin'de değiştirilmiş): {label}"))
        for error in content.errors:
            self.stdout.write(self.style.ERROR(f"  hata: {error}"))

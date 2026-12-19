from django.core.management.base import BaseCommand

from cosmocritica.modules.astrology.kb_content import coverage, seed_content
from cosmocritica.modules.astrology.kb_structure import sync_structure


class Command(BaseCommand):
    help = (
        "Astroloji yorum metinleri: satırları eşitler, kb_data/*.yaml metinlerini yazar. "
        "Admin'de düzenlenmiş kayıtlar atlanır (--force ile üzerine yazılır)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force", action="store_true", help="Editörün değiştirdiği metinlerin de üzerine yaz."
        )
        parser.add_argument(
            "--coverage", action="store_true", help="Yalnızca YAML'ın ne kadarının yazıldığını göster."
        )

    def handle(self, *args, **options):
        if options["coverage"]:
            for kind, (written, total) in coverage().items():
                self.stdout.write(f"{kind:10} {written:4}/{total}")
            return
        self.stdout.write(self.style.SUCCESS(f"Yapı: {sync_structure()}"))
        report = seed_content(force=options["force"])
        self.stdout.write(self.style.SUCCESS(f"Metin: {report}"))
        for key in report.conflicts:
            self.stdout.write(self.style.WARNING(f"  atlandı (admin'de değiştirilmiş): {key}"))
        for error in report.errors:
            self.stdout.write(self.style.ERROR(f"  hata: {error}"))

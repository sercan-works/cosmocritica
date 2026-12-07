from django.core.management.base import BaseCommand

from cosmocritica.charts.retention import purge_unclaimed


class Command(BaseCommand):
    help = 'Hesaba bağlanmamış (anonim) kişi ve haritaları, ziyaretçi COSMO_RETENTION_DAYS["unclaimed"] gündür gelmemişse kalıcı olarak siler.'

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, help="Varsayılan saklama süresi yerine bu kadar gün.")
        parser.add_argument("--dry-run", action="store_true", help="Silmeden yalnızca say.")

    def handle(self, *args, days=None, dry_run=False, **options):
        result = purge_unclaimed(days, dry_run=dry_run)
        verb = "silinecek" if dry_run else "silindi"
        message = f"Harita {verb}: {result['charts']} · kişi {verb}: {result['people']}"
        if result["skipped_people"]:
            message += f" · başka haritada kullanıldığı için kalan kişi: {result['skipped_people']}"
        self.stdout.write(self.style.SUCCESS(message))

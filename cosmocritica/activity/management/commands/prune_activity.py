from django.core.management.base import BaseCommand

from cosmocritica.activity.retention import prune_activity


class Command(BaseCommand):
    help = (
        "Saklama süresini (COSMO_RETENTION_DAYS['activity']) aşan aktivite kayıtlarını ve hiçbir şeye "
        "bağlı olmayan eski ziyaretçileri siler. Önce purge_unclaimed çalıştırın."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, help="Varsayılan saklama süresi yerine bu kadar gün.")
        parser.add_argument("--dry-run", action="store_true", help="Silmeden yalnızca say.")

    def handle(self, *args, days=None, dry_run=False, **options):
        result = prune_activity(days, dry_run=dry_run)
        verb = "silinecek" if dry_run else "silindi"
        self.stdout.write(
            self.style.SUCCESS(
                f"Aktivite kaydı {verb}: {result['activity']} · ziyaretçi {verb}: {result['visitors']}"
            )
        )

"""Create version 1 drafts of every legal text that doesn't exist yet.

Idempotent: kinds that already have any version are left untouched, so texts
edited in the admin (or newer versions) are never overwritten.
"""

from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from cosmocritica.legal.models import DocumentKind, LegalDocument

DRAFTS = Path(__file__).resolve().parents[2] / "drafts"

SEED = {
    DocumentKind.PRIVACY_NOTICE: (
        "KVKK Aydınlatma Metni",
        "Kişisel verilerinizin nasıl ve neden işlendiğine dair bilgilendirme.",
    ),
    DocumentKind.PRIVACY_POLICY: ("Gizlilik Politikası", "Verilerinizi nasıl koruduğumuz."),
    DocumentKind.COOKIE_POLICY: ("Çerez Politikası", "Hangi çerezleri neden kullandığımız."),
    DocumentKind.TERMS: ("Kullanım Koşulları", "Hizmetin kullanım şartları."),
    DocumentKind.MARKETING_CONSENT: (
        "Ticari Elektronik İleti Açık Rıza Metni",
        "Yenilikler ve kampanyalar hakkında e-posta almak istiyorum.",
    ),
    DocumentKind.THIRD_PARTY: (
        "Üçüncü Kişi Verisi Beyanı",
        "Eklediğim kişilerin bilgilerini onların izniyle girdiğimi beyan ederim.",
    ),
    DocumentKind.AI_PROCESSING: (
        "Yapay Zekâ Yorumu Açık Rıza Metni",
        "Tarot açılımımın yorumlanması için kartlarımın ve sorumun yurt dışındaki yapay zekâ "
        "hizmet sağlayıcısına aktarılmasına rıza veriyorum.",
    ),
    DocumentKind.AI_RECTIFY: (
        "Yükselen Bulucu Yapay Zekâ Açık Rıza Metni",
        "Doğum hikâyemin ve sonucun özetinin, yükselen bulucuda Claude ile işlenmek üzere yurt dışındaki "
        "yapay zekâ hizmet sağlayıcısına aktarılmasına rıza veriyorum.",
    ),
}


class Command(BaseCommand):
    help = "Seed draft legal documents (KVKK) — requires legal review before going live."

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        for kind, (title, summary) in SEED.items():
            if LegalDocument.objects.filter(kind=kind).exists():
                continue
            LegalDocument.objects.create(
                kind=kind,
                version=1,
                title=title,
                summary=summary,
                body_md=(DRAFTS / f"{kind.value}.md").read_text(encoding="utf-8"),
                is_current=True,
                is_draft=True,
            )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Legal documents created: {created}"))
        if created:
            self.stdout.write(self.style.WARNING("Drafts — have them reviewed by a lawyer before launch."))

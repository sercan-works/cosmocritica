from django.core.management.base import BaseCommand, CommandError

from cosmocritica.modules.humandesign.kb_content import (
    CHILDREN,
    REQUIRED,
    coverage,
    load_data,
    validate_values,
)
from cosmocritica.modules.humandesign.kb_sections import SECTIONS


class Command(BaseCommand):
    help = (
        "kb_data/*.yaml dosyalarını denetler (bölüm, anahtar, alan, markdown) ve "
        "bilgi bankasının ne kadarının yazıldığını gösterir."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--strict",
            action="store_true",
            help="Eksik metin (başlık dışında: " + ", ".join(REQUIRED) + ") varsa da hata ver.",
        )

    def handle(self, *args, **options):
        errors: list[str] = []
        for data in load_data():
            spec = SECTIONS.get(data.section)
            if spec is None:
                errors.append(f"{data.path.name}: bilinmeyen bölüm “{data.section}”")
                continue
            keys = set(spec.model.objects.values_list("key", flat=True))
            for key, values in data.entries.items():
                label = f"{data.path.name} {data.section}:{key}"
                if key not in keys:
                    errors.append(f"{label}: böyle bir kayıt yok")
                    continue
                errors += validate_values(
                    spec.model, label, {k: v for k, v in values.items() if k not in CHILDREN}
                )
                for child_key, (model, _parent, _key_field) in CHILDREN.items():
                    for child, child_values in (values.get(child_key) or {}).items():
                        errors += validate_values(model, f"{label}/{child}", child_values)

        self.stdout.write(f"{'bölüm':<14}{'toplam':>8}{'tam':>8}{'yayında':>10}")
        incomplete = 0
        for section, total, complete, published in coverage():
            incomplete += total - complete
            self.stdout.write(f"{section:<14}{total:>8}{complete:>8}{published:>10}")
        for error in errors:
            self.stdout.write(self.style.ERROR(error))
        if errors:
            raise CommandError(f"{len(errors)} hata.")
        if options["strict"] and incomplete:
            raise CommandError(f"{incomplete} kaydın metni eksik.")
        self.stdout.write(self.style.SUCCESS("YAML dosyaları geçerli."))

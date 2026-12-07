"""Recompute stored Human Design results (after an engine upgrade or a data fix).

Stale rows are those whose ``input_hash`` no longer matches what the current
engine and ephemeris would produce; ``--all`` recomputes everything.
"""

from django.core.management.base import BaseCommand

from cosmocritica.charts.models import Chart, Person
from cosmocritica.modules.humandesign import services
from cosmocritica.modules.humandesign.models import DesignRevision


class Command(BaseCommand):
    help = "Human Design tasarımlarını ve grup haritalarını yeniden hesaplar."

    def add_arguments(self, parser):
        parser.add_argument(
            "--all", action="store_true", help="Güncel olanlar dahil hepsini yeniden hesapla."
        )
        parser.add_argument("--person", help="Yalnızca bu kişi (public_id).")
        parser.add_argument("--dry-run", action="store_true", help="Yalnızca kaç kaydın eskidiğini say.")

    def handle(self, *args, **options):
        people = Person.objects.alive().filter(hd_design__isnull=False).order_by("pk")
        if options["person"]:
            people = people.filter(public_id=options["person"])
        stale = 0
        changed = 0
        revisions_before = DesignRevision.objects.count()
        for person in people.iterator(chunk_size=500):
            design = person.hd_design
            is_stale = design.input_hash != services.expected_hash(person)
            stale += is_stale
            if options["dry_run"] or not (is_stale or options["all"]):
                continue
            _design, did_change = services.ensure_design(person, force=options["all"], reason="command")
            changed += did_change
        if options["dry_run"]:
            self.stdout.write(f"Eskimiş tasarım: {stale}")
            return
        charts = 0
        qs = Chart.objects.alive().filter(module=services.MODULE)
        if options["person"]:
            qs = qs.filter(members__person__public_id=options["person"])
        for chart in qs.distinct().iterator(chunk_size=200):
            charts += services.refresh_chart(chart)
        revisions = DesignRevision.objects.count() - revisions_before
        self.stdout.write(
            self.style.SUCCESS(
                f"Yeniden hesaplanan tasarım: {changed} · güncellenen harita: {charts} · "
                f"özelliği değişen kişi: {revisions}"
            )
        )

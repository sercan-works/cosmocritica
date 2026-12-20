"""Fit the rising-sign finder's evidence weights on its trial sessions.

Re-scores every finished trial session (someone who knows their birth time used the finder
without it) with the current engine, fits one weight per evidence kind and saves the result
as an *inactive* tuning. Review it in the admin (Yükselen bulucu ayarları) and activate it
there; nothing changes for visitors until then.

    python manage.py rectify_calibrate             # fit and save
    python manage.py rectify_calibrate --dry-run   # fit and print only
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from cosmocritica.modules.astrology.engine import rectification as R
from cosmocritica.modules.astrology.rectify import calibration


class Command(BaseCommand):
    help = "Fit the rising-sign finder's evidence weights on trial sessions (saved inactive)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Print the result without saving it.")
        parser.add_argument(
            "--min-sessions",
            type=int,
            default=calibration.MIN_SESSIONS,
            help="Below this many sessions the result is marked as not enough data.",
        )
        parser.add_argument("--folds", type=int, default=5, help="Cross-validation folds.")
        parser.add_argument("--limit", type=int, default=None, help="Use only the most recent N sessions.")

    def handle(self, *args, **options):
        try:
            row, cases = calibration.run_tuning(
                min_sessions=options["min_sessions"],
                folds=options["folds"],
                save=not options["dry_run"],
                limit=options["limit"],
            )
        except calibration.NoTrials:
            raise CommandError("No finished trial session yet: nothing to tune on.") from None
        scores = row.scores
        self.stdout.write(f"Trial sessions: {len(cases)} (engine {R.RECTIFICATION_VERSION})")
        self.stdout.write(
            "Mean log2 share of the true sign: "
            f"starting shares {scores['prior']:.3f}, current weights {scores['start']:.3f}, "
            f"fitted {scores['fitted']:.3f}"
        )
        if scores["cv_gain"] is not None:
            self.stdout.write(
                f"Held-out gain over current weights: {scores['cv_gain']:+.3f} bits per session"
            )
        for kind in R.tuning.KINDS:
            before, after = scores["start_weights"][kind], row.weights[kind]
            mark = "" if before == after else "  ←"
            self.stdout.write(f"  {kind:<9} {before:.2f} → {after:.2f}{mark}")
        if not scores["enough"]:
            self.stdout.write(
                self.style.WARNING(
                    "Not recommended: too few sessions or no held-out gain. Collect more trial sessions."
                )
            )
        if options["dry_run"]:
            self.stdout.write("Dry run: nothing saved.")
        else:
            self.stdout.write(
                self.style.SUCCESS(f"Saved inactive tuning #{row.pk}: activate it in the admin.")
            )

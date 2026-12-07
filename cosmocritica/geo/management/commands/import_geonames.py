"""Import GeoNames countries, first-level regions and cities (population ≥ 1000).

Data © GeoNames, CC BY 4.0 — attribution is shown on the /hakkinda/ page.
Files are read from ``settings.COSMO_GEONAMES_DIR`` and downloaded if missing.
"""

import csv
import io
import shutil
import sys
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from babel import Locale
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from cosmocritica.geo.models import Admin1, City, Country
from cosmocritica.geo.normalize import is_latin, tr_fold

BASE_URL = "https://download.geonames.org/export/dump/"
FILES = ("countryInfo.txt", "admin1CodesASCII.txt", "cities1000.zip")
BATCH = 5000
MAX_TERMS = 1500

#: GeoNames ships some Turkish names in English/ASCII form; normalise them for display.
TR_NAME_FIXES = {"Istanbul": "İstanbul", "Canakkale": "Çanakkale"}


def _terms_field(terms: set[str]) -> str:
    """'| a | b |' — every alternate is delimited on both sides so a LIKE '%| query%'
    is a word-start match that the trigram index can serve."""
    out, size = [], 2
    for term in sorted(terms, key=len):
        if size + len(term) + 3 > MAX_TERMS:
            break
        out.append(term)
        size += len(term) + 3
    return f"| {' | '.join(out)} |" if out else ""


def clean_name(name: str, country_code: str) -> str:
    if country_code != "TR":
        return name
    name = name.removesuffix(" Province")
    return TR_NAME_FIXES.get(name, name)


csv.field_size_limit(sys.maxsize)


def _rows(fh):
    for line in fh:
        if line.startswith("#") or not line.strip():
            continue
        yield line.rstrip("\n").split("\t")


class Command(BaseCommand):
    help = "Import GeoNames countries, admin1 regions and cities1000 (idempotent upsert)."

    def add_arguments(self, parser):
        parser.add_argument("--path", type=Path, default=None, help="Directory holding the GeoNames files.")
        parser.add_argument(
            "--country", action="append", help="Only import these country codes (repeatable)."
        )

    def handle(self, *args, path=None, country=None, **options):
        root = Path(path or settings.COSMO_GEONAMES_DIR)
        root.mkdir(parents=True, exist_ok=True)
        for name in FILES:
            self._ensure(root / name)
        only = {c.upper() for c in country} if country else None
        with transaction.atomic():
            n_countries = self._countries(root / "countryInfo.txt")
            n_regions = self._regions(root / "admin1CodesASCII.txt")
            n_cities = self._cities(root / "cities1000.zip", only)
        self.stdout.write(
            self.style.SUCCESS(f"Imported {n_countries} countries, {n_regions} regions, {n_cities} cities.")
        )

    def _ensure(self, target: Path) -> None:
        if target.exists():
            return
        self.stdout.write(f"Downloading {target.name} …")
        with urllib.request.urlopen(BASE_URL + target.name, timeout=120) as resp, target.open("wb") as out:
            shutil.copyfileobj(resp, out, length=1 << 20)

    def _countries(self, path: Path) -> int:
        territories = Locale("tr").territories
        objs = []
        with path.open(encoding="utf-8") as fh:
            for cols in _rows(fh):
                code, name, population, geonameid = cols[0], cols[4], cols[7], cols[16]
                objs.append(
                    Country(
                        code=code,
                        name=name,
                        name_tr=territories.get(code, name),
                        geonameid=int(geonameid) if geonameid else None,
                        population=int(population or 0),
                    )
                )
        Country.objects.bulk_create(
            objs,
            update_conflicts=True,
            unique_fields=["code"],
            update_fields=["name", "name_tr", "geonameid", "population"],
        )
        return len(objs)

    def _regions(self, path: Path) -> int:
        known = set(Country.objects.values_list("code", flat=True))
        objs = []
        with path.open(encoding="utf-8") as fh:
            for code, name, ascii_name, geonameid in _rows(fh):
                cc = code.split(".", 1)[0]
                if cc in known:
                    objs.append(
                        Admin1(
                            code=code,
                            country_id=cc,
                            name=clean_name(name, cc),
                            ascii_name=ascii_name,
                            geonameid=int(geonameid),
                        )
                    )
        Admin1.objects.bulk_create(
            objs,
            update_conflicts=True,
            unique_fields=["code"],
            update_fields=["country", "name", "ascii_name", "geonameid"],
        )
        return len(objs)

    def _cities(self, path: Path, only: set[str] | None) -> int:
        countries = {c.code: c for c in Country.objects.all()}
        regions = {a.code: a for a in Admin1.objects.all()}
        total, batch = 0, []
        with zipfile.ZipFile(path) as zf, zf.open("cities1000.txt") as raw:
            for cols in _rows(io.TextIOWrapper(raw, encoding="utf-8")):
                cc = cols[8]
                if cc not in countries or (only and cc not in only):
                    continue
                batch.append(self._city(cols, countries[cc], regions.get(f"{cc}.{cols[10]}")))
                if len(batch) >= BATCH:
                    total += self._flush(batch)
                    batch = []
        return total + self._flush(batch)

    @staticmethod
    def _city(cols, country: Country, region: Admin1 | None) -> City:
        geonameid, ascii_name, alternates = cols[0], cols[2], cols[3]
        name = clean_name(cols[1], country.code)
        terms = {tr_fold(a) for a in alternates.split(",") if a and is_latin(a)} - {tr_fold(name)}
        parts = [name]
        if region and region.name != name:
            parts.append(region.name)
        parts.append(country.display_name)
        return City(
            geonameid=int(geonameid),
            name=name,
            ascii_name=ascii_name,
            display_name=", ".join(parts),
            search_key=tr_fold(name),
            search_terms=_terms_field(terms),
            country_id=country.code,
            admin1=region,
            latitude=round(float(cols[4]), 6),
            longitude=round(float(cols[5]), 6),
            timezone=cols[17],
            population=int(cols[14] or 0),
            feature_code=cols[7],
            gn_modified=date.fromisoformat(cols[18]) if cols[18] else None,
        )

    @staticmethod
    def _flush(batch: list[City]) -> int:
        if batch:
            City.objects.bulk_create(
                batch,
                update_conflicts=True,
                unique_fields=["geonameid"],
                update_fields=[
                    "name",
                    "ascii_name",
                    "display_name",
                    "search_key",
                    "search_terms",
                    "country",
                    "admin1",
                    "latitude",
                    "longitude",
                    "timezone",
                    "population",
                    "feature_code",
                    "gn_modified",
                ],
            )
        return len(batch)

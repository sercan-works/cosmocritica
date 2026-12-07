import io
import zipfile

import pytest
from django.core.management import call_command

from cosmocritica.geo.models import Admin1, City, Country
from cosmocritica.geo.normalize import is_latin, tr_fold
from cosmocritica.geo.search import search_cities


@pytest.mark.parametrize(
    ("raw", "folded"),
    [
        ("İZMİR", "izmir"),
        ("izmır", "izmir"),
        ("Kadıköy", "kadikoy"),
        ("ISPARTA", "isparta"),  # dotless capital I → ı → i
        ("  Şanlı-Urfa ", "sanli urfa"),
        ("Münih", "munih"),
    ],
)
def test_tr_fold(raw, folded):
    assert tr_fold(raw) == folded


def test_is_latin():
    assert is_latin("Londra")
    assert not is_latin("Лондон")
    assert not is_latin("123")


def _city(pk, name, country, population, terms=(), tz="Europe/Istanbul"):
    return City.objects.create(
        geonameid=pk,
        name=name,
        display_name=f"{name}, {country.name_tr}",
        search_key=tr_fold(name),
        search_terms=f"| {' | '.join(terms)} |" if terms else "",
        country=country,
        latitude=0,
        longitude=0,
        timezone=tz,
        population=population,
    )


@pytest.fixture
def world(db):
    tr = Country.objects.create(code="TR", name="Turkey", name_tr="Türkiye")
    gb = Country.objects.create(code="GB", name="United Kingdom", name_tr="Birleşik Krallık")
    gr = Country.objects.create(code="GR", name="Greece", name_tr="Yunanistan")
    it = Country.objects.create(code="IT", name="Italy", name_tr="İtalya")
    _city(1, "İzmir", tr, 2_500_000)
    _city(2, "İzmit", tr, 300_000)
    _city(3, "Izmail", Country.objects.create(code="UA", name="Ukraine", name_tr="Ukrayna"), 70_000)
    _city(4, "London", gb, 8_900_000, ["londra", "londres"], tz="Europe/London")
    _city(5, "Athens", gr, 660_000, ["atina", "athina"], tz="Europe/Athens")
    _city(6, "Atina", it, 4_000, tz="Europe/Rome")
    _city(7, "Ankara", tr, 5_600_000)
    _city(8, "Kadıköy", tr, 2_700)
    _city(9, "Babadağ", tr, 6_000, ["kadikoy"])


def test_prefix_prefers_turkish_and_big(world):
    assert [c.name for c in search_cities("izm")][:2] == ["İzmir", "İzmit"]


def test_turkish_exonym_finds_foreign_city(world):
    assert search_cities("Londra")[0].name == "London"


def test_exonym_of_big_city_beats_small_homonym(world):
    assert search_cities("atina")[0].name == "Athens"


def test_primary_exact_beats_former_name(world):
    assert search_cities("kadikoy")[0].name == "Kadıköy"


def test_typo_falls_back_to_fuzzy(world):
    assert search_cities("ankra")[0].name == "Ankara"


def test_short_query_returns_nothing(world):
    assert search_cities("i") == []


def test_api(client, world):
    response = client.get("/api/v1/geo/cities/", {"q": "izmır"})
    assert response.status_code == 200
    first = response.json()["results"][0]
    assert first["name"] == "İzmir"
    assert first["tz"] == "Europe/Istanbul"


def test_api_rate_limit(client, world):
    for _ in range(60):
        assert client.get("/api/v1/geo/cities/", {"q": "iz"}).status_code == 200
    blocked = client.get("/api/v1/geo/cities/", {"q": "iz"})
    assert blocked.status_code == 429
    assert int(blocked["Retry-After"]) > 0


def test_import_command(db, tmp_path):
    (tmp_path / "countryInfo.txt").write_text(
        "#ISO\tISO3\tISO-Numeric\tfips\tCountry\tCapital\tArea\tPopulation\tContinent\ttld\tCurrencyCode"
        "\tCurrencyName\tPhone\tPostal\tPostalRegex\tLanguages\tgeonameid\tneighbours\tEquivalentFipsCode\n"
        "TR\tTUR\t792\tTU\tTurkey\tAnkara\t780580\t85000000\tAS\t.tr\tTRY\tLira\t90\t\t\ttr-TR\t298795\t\t\n",
        encoding="utf-8",
    )
    (tmp_path / "admin1CodesASCII.txt").write_text(
        "TR.35\tİzmir Province\tIzmir\t311044\nTR.34\tIstanbul\tIstanbul\t745042\n", encoding="utf-8"
    )
    row = "\t".join(
        [
            "311046",
            "Izmir",
            "Izmir",
            "Smyrna,Esmirna,Измир",
            "38.41273",
            "27.13838",
            "P",
            "PPLA",
            "TR",
            "",
            "35",
            "",
            "",
            "",
            "2500603",
            "",
            "122",
            "Europe/Istanbul",
            "2023-01-01",
        ]
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("cities1000.txt", row + "\n")
    (tmp_path / "cities1000.zip").write_bytes(buffer.getvalue())

    call_command("import_geonames", path=tmp_path)
    call_command("import_geonames", path=tmp_path)  # idempotent upsert

    assert Country.objects.get(code="TR").name_tr == "Türkiye"
    assert Admin1.objects.get(code="TR.35").name == "İzmir"  # " Province" stripped
    assert Admin1.objects.get(code="TR.34").name == "İstanbul"
    city = City.objects.get(geonameid=311046)
    assert city.display_name == "Izmir, İzmir, Türkiye"
    assert city.search_terms == "| smyrna | esmirna |"
    assert city.timezone == "Europe/Istanbul"
    assert City.objects.count() == 1

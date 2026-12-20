"""The natal reading: reading-text rows, their seed, and the plain-language chart view."""

from __future__ import annotations

from io import StringIO

import pytest
import yaml
from django.core.management import call_command
from django.urls import reverse

from cosmocritica.charts.models import Chart
from cosmocritica.core.antibot import antibot_data
from cosmocritica.kb.models import KBStatus
from cosmocritica.kb.seeding import text_fields, text_hash
from cosmocritica.modules.astrology import kb_keys as K
from cosmocritica.modules.astrology import reading
from cosmocritica.modules.astrology.kb_content import coverage, load_data, seed_content
from cosmocritica.modules.astrology.kb_structure import row_for, sync_structure
from cosmocritica.modules.astrology.models import AstroText

NATAL = reverse("astrology:natal-create")


def natal_post(city, **overrides) -> dict:
    data = {
        "name": "Ayşe",
        "birth_date": "1985-06-15",
        "time_accuracy": "exact",
        "birth_time": "14:30",
        "place": city.display_name,
        "city_id": str(city.pk),
        "time_window": "60",
    }
    data.update(overrides)
    return {**data, **antibot_data()}


# --- keys and rows -----------------------------------------------------------------------


def test_catalogue_has_every_combination_once():
    keys = K.all_keys()
    # 45 planet pairs less 3 generational ones, three tones each, less the tones Mercury and
    # Venus cannot make with the Sun or each other; then 10 planets on each of the two angles.
    pairs = (45 - 3) * 3 - 2 - 2 - 1 + 10 * 2
    money = 12 + 12 + 12 + 10  # 2nd house signs, its ruler's houses, Jupiter's houses, planets in the 2nd
    # Synastry: 11 points paired with each other and themselves (66) less the 14 pairs the age gap
    # alone explains, three tones each; 10 planets in the other's 12 houses; six areas in four
    # bands; three overall bands.
    synastry = (66 - 14) * 3 + 10 * 12 + 6 * 4 + 3
    # Daily transits: Sun, Mercury, Venus and Mars to the 10 planets and 2 angles in three tones, the
    # Moon's conjunction and opposition to the Sun, Moon and Ascendant; the Moon in 12 signs; the Moon
    # and the Sun in 12 houses; four phases; eight planets turning retrograde and direct; four day tones.
    transits = 4 * 12 * 3 + 3 * 2 + 12 + 2 * 12 + 4 + 8 * 2 + 4
    assert (
        len(keys)
        == len(set(keys))
        == (12 + 16 + 12 + 4 + 3 + 15 * 12 + 13 * 12 + 5 + pairs + money + synastry + transits)
    )
    assert "tr_pair:moon:sun:hard" in keys
    assert "tr_pair:moon:moon:soft" not in keys  # the Moon is read only head on
    assert "tr_pair:moon:venus:blend" not in keys
    assert "tr_pair:venus:mc:hard" in keys
    assert "sky:retro:mercury" in keys
    assert "sky:retro:sun" not in keys  # the Sun never turns back
    assert "in_sign:asc:leo" in keys
    assert "in_house:north_node:7" in keys
    assert "in_house:asc:1" not in keys  # the angles make the houses
    assert "in_sign:south_node:aries" not in keys  # read through the North Node's axis
    assert "pair:sun:moon:hard" in keys
    assert "pair:venus:asc:blend" in keys
    assert "pair:sun:mercury:hard" not in keys  # never more than 28° apart
    assert "pair:mercury:venus:hard" not in keys  # never more than 76° apart
    assert not any(k.startswith("pair:uranus:neptune") for k in keys)  # a generation's theme
    assert "pair:venus:asc:soft" not in keys  # an angle is read only when a planet sits on it


def test_generated_titles_are_turkish():
    assert row_for("in_sign:sun:aries") == (
        {"kind": "in_sign", "body": "sun", "sign": "aries", "house": None, "other": "", "tone": ""},
        "Güneş · Koç burcunda",
    )
    assert row_for("pair:sun:moon:soft") == (
        {"kind": "pair", "body": "sun", "sign": "", "house": None, "other": "moon", "tone": "soft"},
        "Güneş – Ay · uyumlu açı",
    )
    assert row_for("pair:mars:mc:blend")[1] == "Mars – Tepe noktası · kavuşum"
    assert row_for("aspect:square")[1] == "Kare"
    assert row_for("money:sign:taurus") == (
        {"kind": "money", "body": "", "sign": "taurus", "house": None, "other": "", "tone": ""},
        "Para · 2. ev Boğa burcunda",
    )
    assert row_for("money:ruler:10")[1] == "Para · 2. evin yöneticisi 10. evde"
    assert row_for("money:jupiter:5")[0]["body"] == "jupiter"
    assert row_for("money:planet:saturn")[1] == "Para · Satürn 2. evde"
    assert row_for("in_house:north_node:7")[1] == "Kuzey Ay Düğümü · 7. evde"
    assert row_for("house:10")[1] == "10. ev"
    assert row_for("body:mc")[1] == "Tepe noktası"
    assert row_for("syn_pair:moon:venus:soft") == (
        {"kind": "syn_pair", "body": "moon", "sign": "", "house": None, "other": "venus", "tone": "soft"},
        "Sinastri · Ay – Venüs · uyumlu açı",
    )
    assert row_for("syn_house:venus:7") == (
        {"kind": "syn_house", "body": "venus", "sign": "", "house": 7, "other": "", "tone": ""},
        "Sinastri · Venüs öbürünün 7. evinde",
    )
    assert row_for("syn_area:duty:low")[1] == "Sinastri · Sorumluluk duygusu · emek istiyor"
    assert row_for("syn_all:mid")[1] == "Sinastri · genel · uyum ve gerilim dengede"
    assert row_for("tr_pair:venus:sun:soft") == (
        {"kind": "tr_pair", "body": "venus", "sign": "", "house": None, "other": "sun", "tone": "soft"},
        "Transit · Venüs → doğum haritasında Güneş · uyumlu açı",
    )
    assert row_for("tr_sign:moon:leo")[1] == "Transit · Ay Aslan burcunda"
    assert row_for("tr_house:sun:5")[0]["house"] == 5
    assert row_for("tr_house:sun:5")[1] == "Transit · Güneş 5. evinizde"
    assert row_for("sky:full_moon")[1] == "Gökyüzü · Dolunay"
    assert row_for("sky:retro:mercury") == (
        {"kind": "sky", "body": "mercury", "sign": "", "house": None, "other": "", "tone": ""},
        "Gökyüzü · Merkür geri harekete başlıyor",
    )
    assert row_for("day:tense")[1] == "Günün tonu · gergin"


@pytest.mark.django_db
def test_migrate_creates_and_seeds_every_row():
    assert AstroText.objects.count() == len(K.all_keys())
    assert not AstroText.objects.filter(keynote="").exists()
    assert not AstroText.objects.filter(summary="").exists()
    sun = AstroText.objects.get(key="in_sign:sun:aries")
    assert (sun.title, sun.status) == ("Güneş · Koç burcunda", KBStatus.REVIEW)
    assert sun.keynote == "Cesaretle öne çıkan bir benlik"


@pytest.mark.django_db
def test_sync_and_seed_are_idempotent():
    assert (sync_structure().created, sync_structure().updated) == (0, 0)
    report = seed_content()
    assert (report.updated, report.conflicts, report.errors) == (0, [], [])
    assert report.unchanged == len(K.all_keys())


def test_repo_yaml_covers_the_whole_catalogue():
    data, errors = load_data()
    assert errors == []
    assert set(data) == set(K.all_keys())
    assert all(written == total for written, total in coverage().values())


def test_every_money_sign_lists_what_grows_and_what_blocks_abundance():
    data, _errors = load_data()
    for sign in (
        "aries",
        "taurus",
        "gemini",
        "cancer",
        "leo",
        "virgo",
        "libra",
        "scorpio",
        "sagittarius",
        "capricorn",
        "aquarius",
        "pisces",
    ):
        values = data[K.money_sign_key(sign)]
        assert len(values["toward"].splitlines()) == len(values["release"].splitlines()) == 5, sign


def test_every_node_axis_lists_what_to_loosen_and_where_to_grow():
    data, _errors = load_data()
    node_keys = [k for k in data if k.startswith(("in_sign:north_node:", "in_house:north_node:"))]
    assert len(node_keys) == 24
    for key in node_keys:
        toward, release = data[key]["toward"].splitlines(), data[key]["release"].splitlines()
        assert len(toward) >= 4, key
        assert len(release) >= 4, key
        assert not set(toward) & set(release), key
    # Only the node axes and the money signs carry lists.
    assert not [k for k, v in data.items() if ("toward" in v or "release" in v) != K.has_lists(k)]


# --- seeding rules -------------------------------------------------------------------------


def _yaml(directory, name, payload):
    (directory / f"{name}.yaml").write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")


@pytest.mark.django_db
def test_seed_skips_rows_an_editor_changed(tmp_path):
    row = AstroText.objects.get(key="in_house:mars:10")
    row.summary = "Editörün metni."
    row.save()
    _yaml(tmp_path, "mars", {"body": "mars", "houses": {10: {"keynote": "Yeni", "summary": "Yeni metin."}}})
    report = seed_content(data_dir=tmp_path)
    assert report.conflicts == ["in_house:mars:10"]
    row.refresh_from_db()
    assert row.summary == "Editörün metni."

    forced = seed_content(data_dir=tmp_path, force=True)
    assert forced.updated == 1
    row.refresh_from_db()
    assert (row.keynote, row.summary) == ("Yeni", "Yeni metin.")


@pytest.mark.django_db
def test_seed_stores_lists_one_item_per_line(tmp_path):
    entry = {"keynote": "K", "summary": "S.", "toward": ["  Birinci adım", "İkinci adım"], "release": [3]}
    _yaml(tmp_path, "north_node", {"body": "north_node", "signs": {"aries": entry}})
    report = seed_content(data_dir=tmp_path, force=True)
    assert report.errors == ["in_sign:north_node:aries: “release” metin listesi olmalı"]
    _yaml(
        tmp_path,
        "north_node",
        {"body": "north_node", "signs": {"aries": {**entry, "release": ["Eski alışkanlık"]}}},
    )
    assert seed_content(data_dir=tmp_path, force=True).updated == 1
    row = AstroText.objects.get(key="in_sign:north_node:aries")
    assert (row.toward, row.release) == ("Birinci adım\nİkinci adım", "Eski alışkanlık")


def test_node_list_migration_keeps_editor_ownership():
    from importlib import import_module
    from types import SimpleNamespace

    migration = import_module("cosmocritica.modules.astrology.migrations.0004_node_lists")
    row = SimpleNamespace(
        title_tr="T", keynote_tr="K", summary_tr="S", body_md_tr="", toward_tr="", release_tr=""
    )
    seeded = migration._hash(row, migration.OLD_FIELDS)
    # The seed now hashes the (empty) lists too: an untouched row's stored hash no longer
    # matches, and the migration's new hash is the one the seed computes.
    assert migration._hash(row, migration.NEW_FIELDS) == text_hash(row, text_fields(AstroText))
    assert seeded != migration._hash(row, migration.NEW_FIELDS)


@pytest.mark.django_db
def test_admin_shows_the_lists_on_node_texts_only(rf, admin_user):
    from django.contrib import admin

    model_admin = admin.site._registry[AstroText]
    request = rf.get("/")
    request.user = admin_user
    node = AstroText.objects.get(key="in_house:north_node:7")
    sun = AstroText.objects.get(key="in_house:sun:7")
    assert {"toward", "release"} <= set(model_admin.get_fields(request, node))
    assert not {"toward", "release"} & set(model_admin.get_fields(request, sun))
    assert model_admin.get_fields(request, node)[-1] == "status"


@pytest.mark.django_db
def test_seed_reports_unknown_keys_and_fields(tmp_path):
    _yaml(tmp_path, "basics", {"signs": {"ophiuchus": {"keynote": "x"}}, "houses": {1: {"motto": "x"}}})
    report = seed_content(data_dir=tmp_path)
    assert "sign:ophiuchus: böyle bir anahtar yok" in report.errors
    assert "house:1: bilinmeyen alan “motto”" in report.errors


@pytest.mark.django_db
def test_seed_command_reports_coverage():
    out = StringIO()
    call_command("seed_astro_kb", "--coverage", stdout=out)
    assert "in_sign     180/180" in out.getvalue()
    assert "pair        141/141" in out.getvalue()


# --- the reading -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_drafts_are_not_shown_and_fall_back_to_the_sign(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    chart = Chart.objects.get()
    AstroText.objects.filter(key="in_sign:sun:gemini").update(status=KBStatus.DRAFT)
    html = client.get(chart.get_absolute_url()).content.decode()
    assert "Meraklı ve hareketli bir zihin" not in html  # Sun in Gemini (a draft now)
    assert AstroText.objects.get(key="sign:gemini").keynote in html  # Gemini's own text instead


@pytest.mark.django_db
def test_review_note_goes_once_everything_is_published(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    url = Chart.objects.get().get_absolute_url()
    note = "uzman incelemesinden geçiyor"
    assert note in client.get(url).content.decode()
    AstroText.objects.update(status=KBStatus.PUBLISHED)
    assert note not in client.get(url).content.decode()


@pytest.mark.django_db
def test_reading_context_for_a_known_birth_time(client, cities):
    client.post(NATAL, natal_post(cities["izmir"]))
    member = Chart.objects.get().members.select_related("person").get()
    context = reading.reading_context(member, member.person.natal)
    sun = context["planet_groups"][0]["cards"][0]
    assert (sun["key"], sun["sign"]) == ("sun", "İkizler")
    assert sun["sign_text"].keynote == "Meraklı ve hareketli bir zihin"
    assert sun["house_text"].keynote == AstroText.objects.get(key=f"in_house:sun:{sun['house']}").keynote
    assert [g["title"] for g in context["planet_groups"]] == [
        "Kişisel gezegenler",
        "Sosyal gezegenler",
        "Kuşak gezegenleri",
    ]
    assert [c["key"] for c in context["angle_cards"]] == ["asc", "mc"]
    nodes = context["nodes"]
    assert (nodes["north"]["house"] - nodes["south"]["house"]) % 12 == 6
    assert nodes["sign_text"]
    assert nodes["house_text"]
    sign_axis, house_axis = nodes["axes"]
    assert (sign_axis["kind"], sign_axis["route"]) == ("sign", "Akrep → Boğa")
    assert sign_axis["text"].toward[0] == "Kendi emeğinizle maddi ve duygusal güvence kurmak"
    assert sign_axis["text"].release[0] == "Hayatı sürekli kriz ve yoğunluk içinde yaşamak"
    assert (house_axis["kind"], house_axis["route"]) == ("house", "2. ev → 8. ev")
    assert house_axis["areas"] == "Para, değerler ve özgüven → Paylaşım, derin bağ ve dönüşüm"
    assert len(house_axis["text"].toward) == len(house_axis["text"].release) == 4
    money = context["money"]  # 2nd house in Scorpio: Pluto (modern ruler) in the 1st, Jupiter in the 5th
    assert (money["sign"], money["sign_text"].keynote) == ("Akrep", "Derinlikten ve dönüşümden kazanan")
    assert len(money["sign_text"].toward) == len(money["sign_text"].release) == 5
    assert (money["ruler"]["key"], money["ruler"]["house"]) == ("pluto", 1)
    assert money["ruler"]["text"].keynote == "Kendi emeğiniz ve kişiliğiniz"
    assert (money["jupiter"]["house"], money["jupiter"]["text"].keynote) == (5, "Yaratıcılıkta ve keyifte")
    assert [p["key"] for p in money["planets"]] == ["saturn"]
    assert money["uncertain"] is False
    assert len(context["houses"]) == 12
    placed = sum(len(h["bodies"]) for h in context["houses"])
    assert placed == 13  # ten planets, the North Node, Chiron and Lilith
    assert [s["id"] for s in context["sections"]] == [
        "ozet",
        "gezegenler",
        "acilar",
        "yukselen",
        "dugumler",
        "para",
        "kiron-lilith",
        "evler",
        "denge",
    ]
    assert context["balance"]["element_leaders"]
    aspects = context["aspect_cards"]
    tight = aspects[0]  # tightest first: Mercury conjunct Mars within a degree
    assert (tight["key"], tight["aspect"], tight["tone"], tight["strength"]) == (
        "mercury-mars",
        "Kavuşum",
        "",
        "Çok güçlü",
    )
    assert tight["text"].keynote == "Keskin ve hızlı bir zihin"
    assert tight["aspect_text"].keynote == "İki gücün kaynaşması"
    moon_saturn = next(a for a in aspects if a["key"] == "moon-saturn")
    assert (moon_saturn["tone"], moon_saturn["text"].keynote) == ("hard", "Duygusal güvenlik arayışı")
    # Generational pairs and minor aspects stay on the technical view.
    assert all({a["a"]["key"], a["b"]["key"]} - {"uranus", "neptune", "pluto"} for a in aspects)
    assert len(aspects) == 19
    # The seven within 3° come first; the twelve wider ones fold away.
    assert [len(context["aspect_main"]), len(context["aspect_more"])] == [7, 12]
    assert context["aspect_main"] + context["aspect_more"] == aspects


def test_aspect_reading_rules():
    def aspect(a, b, kind, orb=2.0, major=True):
        return {"a": a, "b": b, "aspect": kind, "orb": orb, "major": major}

    assert reading.readable_pair(aspect("sun", "moon", "square")) == ("sun", "moon", "hard")
    assert reading.readable_pair(aspect("moon", "sun", "trine")) == ("sun", "moon", "soft")  # catalogue order
    assert reading.readable_pair(aspect("venus", "asc", "conjunction")) == ("venus", "asc", "blend")
    assert reading.readable_pair(aspect("venus", "asc", "trine")) is None
    assert reading.readable_pair(aspect("uranus", "pluto", "sextile")) is None
    assert reading.readable_pair(aspect("chiron", "sun", "conjunction")) is None
    assert reading.readable_pair(aspect("sun", "moon", "quincunx", major=False)) is None
    assert [reading.strength(o) for o in (0.4, 2.5, 6.0)] == ["Çok güçlü", "Güçlü", "Belirgin"]
    wide = [{"orb": 5.0}] * 6
    assert [len(part) for part in reading.split_aspects(wide)] == [4, 2]  # always a few up front
    assert [len(part) for part in reading.split_aspects([{"orb": 1.0}] * 6 + wide)] == [6, 6]
    assert reading.split_aspects([]) == ([], [])


def test_money_needs_the_houses_and_watches_the_birth_time():
    assert reading.money(reading.Reader({"houses": None, "bodies": {}}, {}, {})) is None
    bodies = {p: {"house": 3, "sign": "aries"} for p in K.PLANET_KEYS}
    bodies["venus"]["house"] = 2  # Taurus on the 2nd: Venus rules it, and sits in it
    result = {
        "houses": {"cusps": [{"sign": "aries"}, {"sign": "taurus"}] + [{"sign": "gemini"}] * 10},
        "bodies": bodies,
    }
    card = reading.money(reading.Reader(result, {}, {"asc_sign": "Koç %60 · Boğa %40"}))
    assert (card["ruler"]["key"], card["ruler"]["house"], card["jupiter"]["house"]) == ("venus", 2, 3)
    assert card["uncertain"] is True
    assert card["planets"] == []  # no text loaded for Venus in the 2nd
    assert {
        "money:sign:taurus",
        "money:ruler:2",
        "money:jupiter:3",
        "money:planet:venus",
    } <= reading.needed_keys(
        {**result, "balance": {"elements": {}, "modalities": {}}, "angles": None, "aspects": []}
    )


@pytest.mark.django_db
def test_aspect_card_falls_back_to_the_aspect_type_text():
    AstroText.objects.filter(key="pair:sun:moon:hard").update(status=KBStatus.DRAFT)
    reader = reading.Reader(
        {"bodies": {}, "aspects": [{"a": "sun", "b": "moon", "aspect": "square", "orb": 0.5, "major": True}]},
        reading.load_texts({"pair:sun:moon:hard", "aspect:square"}),
        {},
    )
    (card,) = reading.aspect_cards(reader)
    assert card["text"] is None
    assert card["aspect_text"].keynote == "Harekete geçiren sürtüşme"


def test_list_items_read_one_per_line():
    assert reading.items("  Birinci\n\n- İkinci\n• Üçüncü  \n") == ("Birinci", "İkinci", "Üçüncü")
    assert reading.items("") == ()


def test_badges_speak_plainly():
    reader = reading.Reader({"bodies": {}}, {}, {})
    assert reader.badges("venus", {"dignities": ["domicile"], "retrograde": True}) == [
        "Kendi burcunda: rahat ve güçlü",
        "Geri hareket: daha içe dönük işler",
    ]
    assert reader.badges("north_node", {"dignities": [], "retrograde": True}) == []


def test_changing_attributes_read_as_shares():
    changing = reading._changing(
        {
            "attributes": {
                "sign:moon": [{"value": "taurus", "share": 0.6}, {"value": "gemini", "share": 0.4}],
                "house:sun": [{"value": 9, "share": 1.0}],
            }
        }
    )
    assert changing == {"sign:moon": "Boğa %60 · İkizler %40"}

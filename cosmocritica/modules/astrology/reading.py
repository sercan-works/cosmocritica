"""The natal reading: each placement in plain words, from the reading texts (``AstroText``).

The chart page's default view. Degrees, cusps, orbs and settings stay on the
technical view (``presenters.natal_context``); here every planet and point is a card
saying what it stands for, what its sign says about you and where (in which house)
it shows, and every major aspect between planets (or a planet on the Ascendant or
MC) is read by its tone. A missing combination text falls back to the sign's, the
house's or the aspect type's own text, so the page reads sensibly while texts are
still being written.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from cosmocritica.charts.models import ChartMember, TimeAccuracy
from cosmocritica.kb.models import KBStatus

from . import kb_keys as K
from . import labels as L
from .engine.data.aspects import TONE
from .engine.data.signs import MODERN_RULER, SIGNS
from .models import AstroText, PersonNatal
from .presenters import TONE_CLASS, balance_rows, body_titles

#: Planet groups, in reading order, with the line each group opens with.
PLANET_GROUPS = (
    (
        gettext_lazy("Kişisel gezegenler"),
        gettext_lazy(
            "Gündelik kişiliğinizi en çok bunlar anlatır: kimliğiniz, duygularınız, düşünme, sevme ve harekete geçme biçiminiz."
        ),
        ("sun", "moon", "mercury", "venus", "mars"),
    ),
    (
        gettext_lazy("Sosyal gezegenler"),
        gettext_lazy("Nerede büyüdüğünüzü ve nerede sorumluluk alarak olgunlaştığınızı gösterir."),
        ("jupiter", "saturn"),
    ),
    (
        gettext_lazy("Kuşak gezegenleri"),
        gettext_lazy(
            "Bir burçta yıllarca kalır, aynı dönemde doğanlarla paylaşılır. Sizi kişisel olarak en çok evleri anlatır."
        ),
        ("uranus", "neptune", "pluto"),
    ),
)
#: Plain-word badges for a planet's dignity in its sign.
DIGNITY_BADGES = {
    "domicile": gettext_lazy("Kendi burcunda: rahat ve güçlü"),
    "exaltation": gettext_lazy("Yüceliminde: en parlak hâli"),
    "detriment": gettext_lazy("Zararında: ifade etmesi çaba ister"),
    "fall": gettext_lazy("Düşüşünde: temkinli çalışır"),
}
#: Bodies whose retrograde motion means something to a reader (the nodes always move back).
RETRO_BADGE = frozenset({*K.PLANET_KEYS, "chiron"}) - {"sun", "moon"}
#: Aspect strength in plain words, by orb (degrees from exact); wider ones read "Belirgin".
STRENGTHS = ((1.0, gettext_lazy("Çok güçlü")), (3.0, gettext_lazy("Güçlü")))
#: Aspects shown up front: the strong ones, and never fewer than this; the rest fold away.
MIN_SHOWN_ASPECTS = 4
#: The three things people ask first, with the question each answers.
BIG_THREE = (
    ("sun", gettext_lazy("Güneş burcunuz"), gettext_lazy("Özünüz")),
    ("moon", gettext_lazy("Ay burcunuz"), gettext_lazy("Duygularınız")),
    ("asc", gettext_lazy("Yükselen burcunuz"), gettext_lazy("Dışa yansıyan tarzınız")),
)


@dataclass(frozen=True)
class Text:
    """What the page shows of one reading text."""

    keynote: str
    summary: str
    in_review: bool = False
    #: Lunar-node texts: steps toward the North Node, habits of the South Node to loosen.
    toward: tuple[str, ...] = ()
    release: tuple[str, ...] = ()


def items(text: str) -> tuple[str, ...]:
    """One list item per non-empty line; a leading dash or bullet an editor typed is dropped."""
    return tuple(stripped for line in text.splitlines() if (stripped := line.strip().lstrip("-•*").strip()))


# --- loading ------------------------------------------------------------------------------


def needed_keys(result: dict) -> set[str]:
    keys = {K.sign_key(s) for s in SIGNS}
    keys |= {K.body_key(b) for b in K.BODY_KEYS}
    keys |= {K.house_key(h) for h in K.HOUSES}
    keys |= {K.element_key(e) for e in result["balance"]["elements"]}
    keys |= {K.modality_key(m) for m in result["balance"]["modalities"]}
    for key, body in result["bodies"].items():
        if key in K.IN_SIGN_KEYS:
            keys.add(K.in_sign_key(key, body["sign"]))
        if key in K.IN_HOUSE_KEYS and body["house"]:
            keys.add(K.in_house_key(key, body["house"]))
    for key, angle in (result["angles"] or {}).items():
        if key in K.IN_SIGN_KEYS:
            keys.add(K.in_sign_key(key, angle["sign"]))
    for aspect in result["aspects"]:
        if found := readable_pair(aspect):
            keys |= {K.pair_key(*found), K.aspect_key(aspect["aspect"])}
    if money_points := _money_points(result):
        sign, ruler, planets = money_points
        bodies = result["bodies"]
        keys |= {K.money_sign_key(sign), K.money_ruler_key(bodies[ruler]["house"])}
        keys |= {K.money_jupiter_key(bodies["jupiter"]["house"])}
        keys |= {K.money_planet_key(p) for p in planets}
    return keys


def _money_points(result: dict) -> tuple[str, str, list[str]] | None:
    """``(2nd house sign, its modern ruler, planets in the 2nd)``; None without a birth time."""
    houses = result["houses"]
    if not houses:
        return None
    sign = houses["cusps"][1]["sign"]
    planets = [p for p in K.PLANET_KEYS if result["bodies"][p]["house"] == 2]
    return sign, str(MODERN_RULER[sign]), planets


def readable_pair(aspect: dict) -> tuple[str, str, str] | None:
    """``(a, b, tone)`` when the reading has a text for this aspect, else None.

    Major aspects between planets (generational pairs left out) and planets conjunct
    the Ascendant or MC; the rest stays on the technical view.
    """
    if not aspect["major"]:
        return None
    pair = K.ordered(aspect["a"], aspect["b"])
    if pair is None:
        return None
    tone = TONE[aspect["aspect"]]
    return (*pair, tone) if tone in K.pair_tones(*pair) else None


def load_texts(keys: set[str]) -> dict[str, Text]:
    """Texts that are ready to show: drafts stay in the admin until an editor moves them on."""
    rows = (
        AstroText.objects.filter(key__in=keys)
        .exclude(status=KBStatus.DRAFT)
        .only("key", "keynote", "summary", "status", "toward", "release")
    )
    return {
        row.key: Text(
            row.keynote,
            row.summary,
            row.status == KBStatus.REVIEW,
            items(row.toward),
            items(row.release),
        )
        for row in rows
        if row.keynote or row.summary
    }


# --- uncertainty --------------------------------------------------------------------------


def _changing(uncertainty: dict | None) -> dict[str, str]:
    """``{attribute: "İkizler %60 · Yengeç %40"}`` for what changes across the birth window."""
    if not uncertainty:
        return {}
    out = {}
    for key, options in uncertainty["attributes"].items():
        if len(options) < 2:
            continue
        values = [
            (_("%(n)s. ev") % {"n": o["value"]}) if key.startswith("house:") else L.label(L.SIGNS, o["value"])
            for o in options
        ]
        out[key] = " · ".join(f"{v} %{round(o['share'] * 100)}" for v, o in zip(values, options, strict=True))
    return out


# --- building blocks ----------------------------------------------------------------------


class Reader:
    def __init__(self, result: dict, texts: dict[str, Text], changing: dict[str, str]):
        self.result, self.texts, self.changing = result, texts, changing

    def text(self, key: str) -> Text | None:
        return self.texts.get(key)

    def theme(self, body: str) -> str:
        found = self.texts.get(K.body_key(body))
        return found.keynote if found else ""

    def sign_text(self, body: str, sign: str) -> Text | None:
        return self.text(K.in_sign_key(body, sign)) or self.text(K.sign_key(sign))

    def house_text(self, body: str, house: int | None) -> Text | None:
        if not house:
            return None
        return self.text(K.in_house_key(body, house)) or self.text(K.house_key(house))

    def house_area(self, house: int | None) -> str:
        found = self.texts.get(K.house_key(house)) if house else None
        return found.keynote if found else ""

    def badges(self, key: str, body: dict) -> list[str]:
        out = [str(DIGNITY_BADGES[d]) for d in body.get("dignities", []) if d in DIGNITY_BADGES]
        if body.get("retrograde") and key in RETRO_BADGE:
            out.append(_("Geri hareket: daha içe dönük işler"))
        return out

    def uncertain(self, key: str) -> list[str]:
        notes = []
        if f"sign:{key}" in self.changing:
            notes.append(
                _("Burcu doğum saatine göre değişebilir: %(o)s") % {"o": self.changing[f"sign:{key}"]}
            )
        if f"house:{key}" in self.changing:
            notes.append(
                _("Evi doğum saatine göre değişebilir: %(o)s") % {"o": self.changing[f"house:{key}"]}
            )
        return notes

    def card(self, key: str) -> dict:
        body = self.result["bodies"][key]
        house = body["house"]
        return {
            "key": key,
            "symbol": L.BODIES[key].symbol,
            "label": L.name_of(key),
            "theme": self.theme(key),
            "sign": L.label(L.SIGNS, body["sign"]),
            "sign_symbol": L.SIGNS[body["sign"]].symbol,
            "house": house,
            "house_area": self.house_area(house),
            "sign_text": self.sign_text(key, body["sign"]),
            "house_text": self.house_text(key, house),
            "badges": self.badges(key, body),
            "uncertain": self.uncertain(key),
        }

    def angle_card(self, key: str) -> dict:
        angle = self.result["angles"][key]
        uncertain_key = f"{key}_sign"
        return {
            "key": key,
            "symbol": L.ANGLES[key].symbol,
            "label": L.name_of(key),
            "theme": self.theme(key),
            "sign": L.label(L.SIGNS, angle["sign"]),
            "sign_symbol": L.SIGNS[angle["sign"]].symbol,
            "house": None,
            "sign_text": self.sign_text(key, angle["sign"]),
            "house_text": None,
            "badges": [],
            "uncertain": [_("Doğum saatine göre değişebilir: %(o)s") % {"o": self.changing[uncertain_key]}]
            if uncertain_key in self.changing
            else [],
        }


def strength(orb: float) -> str:
    for limit, label in STRENGTHS:
        if orb < limit:
            return str(label)
    return _("Belirgin")


def _point(key: str) -> dict:
    term = L.BODIES.get(key) or L.ANGLES[key]
    return {"key": key, "symbol": term.symbol, "label": L.name_of(key)}


def aspect_cards(reader: Reader) -> list[dict]:
    """The readable aspects, tightest first."""
    cards = []
    for aspect in sorted(reader.result["aspects"], key=lambda a: a["orb"]):
        found = readable_pair(aspect)
        if found is None:
            continue
        a, b, tone = found
        kind = aspect["aspect"]
        cards.append(
            {
                "key": f"{a}-{b}",
                "orb": aspect["orb"],
                "a": _point(a),
                "b": _point(b),
                "aspect": L.label(L.ASPECTS, kind),
                "symbol": L.ASPECTS[kind].symbol,
                "tone": TONE_CLASS.get(kind, ""),
                "strength": strength(aspect["orb"]),
                "text": reader.text(K.pair_key(a, b, tone)),
                "aspect_text": reader.text(K.aspect_key(kind)),
            }
        )
    return cards


def split_aspects(cards: list[dict]) -> tuple[list[dict], list[dict]]:
    """Strong aspects first (at least a few), the wider ones behind "daha hafif açılar"."""
    strong = sum(card["orb"] < STRENGTHS[-1][0] for card in cards)
    shown = max(strong, MIN_SHOWN_ASPECTS)
    return cards[:shown], cards[shown:]


def big_three(reader: Reader) -> list[dict]:
    bodies, angles = reader.result["bodies"], reader.result["angles"]
    out = []
    for key, title, question in BIG_THREE:
        point = angles.get(key) if key in L.ANGLES and angles else bodies.get(key)
        if point is None:
            out.append({"key": key, "title": title, "question": question, "missing": True})
            continue
        text = reader.texts.get(K.in_sign_key(key, point["sign"])) or reader.texts.get(
            K.sign_key(point["sign"])
        )
        changing = reader.changing.get(f"sign:{key}") or reader.changing.get(f"{key}_sign")
        out.append(
            {
                "key": key,
                "title": title,
                "question": question,
                "sign": L.label(L.SIGNS, point["sign"]),
                "sign_symbol": L.SIGNS[point["sign"]].symbol,
                "keynote": text.keynote if text else "",
                "uncertain": changing or "",
            }
        )
    return out


def chart_ruler(reader: Reader) -> dict | None:
    ruler = reader.result.get("chart_ruler")
    if not ruler:
        return None
    modern, traditional = ruler["modern"], ruler["traditional"]
    body = reader.result["bodies"][modern]
    return {
        "key": modern,
        "label": L.name_of(modern),
        "symbol": L.BODIES[modern].symbol,
        "sign": L.label(L.SIGNS, body["sign"]),
        "house": body["house"],
        "traditional": L.name_of(traditional) if traditional != modern else "",
    }


def nodes(reader: Reader) -> dict | None:
    bodies = reader.result["bodies"]
    north, south = bodies.get("north_node"), bodies.get("south_node")
    if north is None or south is None:
        return None

    def side(key: str, point: dict) -> dict:
        return {
            "key": key,
            "end": key.removesuffix("_node"),
            "symbol": L.BODIES[key].symbol,
            "label": L.name_of(key),
            "theme": reader.theme(key),
            "sign": L.label(L.SIGNS, point["sign"]),
            "sign_symbol": L.SIGNS[point["sign"]].symbol,
            "house": point["house"],
        }

    north_side, south_side = side("north_node", north), side("south_node", south)
    sign_text = reader.text(K.in_sign_key("north_node", north["sign"]))
    house_text = reader.text(K.in_house_key("north_node", north["house"])) if north["house"] else None
    # Each axis, sign then house, reads south → north: what to loosen, then where to grow.
    axes = []
    if sign_text:
        axes.append(
            {
                "kind": "sign",
                "label": _("Burç ekseni"),
                "route": f"{south_side['sign']} → {north_side['sign']}",
                "areas": "",
                "keynote": "",  # already on the card's closed line
                "text": sign_text,
            }
        )
    if house_text:
        axes.append(
            {
                "kind": "house",
                "label": _("Ev ekseni"),
                "route": _("%(south)s. ev → %(north)s. ev")
                % {"south": south["house"], "north": north["house"]},
                "areas": " → ".join(
                    a for a in (reader.house_area(south["house"]), reader.house_area(north["house"])) if a
                ),
                "keynote": house_text.keynote,
                "text": house_text,
            }
        )
    return {
        "north": north_side,
        "south": south_side,
        "ends": (south_side, north_side),
        "sign_text": sign_text,
        "house_text": house_text,
        "axes": axes,
        "uncertain": reader.uncertain("north_node"),
    }


def money(reader: Reader) -> dict | None:
    """Money and abundance: how you earn (the 2nd house's sign), where the money comes from
    (the house its ruler sits in), where abundance opens (Jupiter's house) and the planets
    in the 2nd house."""
    points = _money_points(reader.result)
    if points is None:
        return None
    sign, ruler, planets = points
    bodies = reader.result["bodies"]
    ruler_house, jupiter_house = bodies[ruler]["house"], bodies["jupiter"]["house"]
    # The 2nd house's sign moves with the Ascendant; the houses with the birth time.
    watched = {"asc_sign", f"house:{ruler}", "house:jupiter", *(f"house:{p}" for p in planets)}
    return {
        "sign": L.label(L.SIGNS, sign),
        "sign_symbol": L.SIGNS[sign].symbol,
        "sign_text": reader.text(K.money_sign_key(sign)),
        "ruler": {
            "key": ruler,
            "label": L.name_of(ruler),
            "symbol": L.BODIES[ruler].symbol,
            "house": ruler_house,
            "text": reader.text(K.money_ruler_key(ruler_house)),
        },
        "jupiter": {
            "label": L.name_of("jupiter"),
            "symbol": L.BODIES["jupiter"].symbol,
            "house": jupiter_house,
            "text": reader.text(K.money_jupiter_key(jupiter_house)),
        },
        "planets": [
            {"key": p, "label": L.name_of(p), "symbol": L.BODIES[p].symbol, "text": text}
            for p in planets
            if (text := reader.text(K.money_planet_key(p)))
        ],
        "uncertain": bool(watched & set(reader.changing)),
    }


def house_cards(reader: Reader) -> list[dict]:
    houses = reader.result["houses"]
    if not houses:
        return []
    occupants: dict[int, list[str]] = {}
    for key in (*K.PLANET_KEYS, *K.POINT_KEYS):
        body = reader.result["bodies"].get(key)
        if body and body["house"]:
            occupants.setdefault(body["house"], []).append(key)
    cards = []
    for number, cusp in enumerate(houses["cusps"], start=1):
        text = reader.texts.get(K.house_key(number))
        cards.append(
            {
                "number": number,
                "area": text.keynote if text else "",
                "summary": text.summary if text else "",
                "sign": L.label(L.SIGNS, cusp["sign"]),
                "sign_symbol": L.SIGNS[cusp["sign"]].symbol,
                "bodies": [
                    {"key": k, "symbol": L.BODIES[k].symbol, "label": L.name_of(k)}
                    for k in occupants.get(number, [])
                ],
            }
        )
    return cards


def _leaders(groups: dict[str, list]) -> list[str]:
    top = max((len(v) for v in groups.values()), default=0)
    return [k for k, v in groups.items() if len(v) == top and top]


def balance(reader: Reader) -> dict:
    groups = reader.result["balance"]
    elements, modalities = groups["elements"], groups["modalities"]

    def leaders(group: dict, vocabulary: dict, key_of) -> list[dict]:
        out = []
        for key in _leaders(group):
            text = reader.texts.get(key_of(key))
            out.append({"key": key, "label": L.label(vocabulary, key), "text": text})
        return out

    return {
        "elements": balance_rows(elements, L.ELEMENTS),
        "modalities": balance_rows(modalities, L.MODALITIES),
        "element_leaders": leaders(elements, L.ELEMENTS, K.element_key),
        "modality_leaders": leaders(modalities, L.MODALITIES, K.modality_key),
        "missing_elements": [L.label(L.ELEMENTS, k) for k in L.ELEMENTS if not elements.get(k)],
    }


def sections(time_known: bool, has_aspects: bool = True) -> list[dict]:
    items = [
        ("ozet", _("Özet")),
        ("gezegenler", _("Gezegenler")),
        ("acilar", _("Açılar")) if has_aspects else None,
        ("yukselen", _("Yükselen ve MC")) if time_known else None,
        ("dugumler", _("Ay düğümleri")),
        ("para", _("Para ve bolluk")) if time_known else None,
        ("kiron-lilith", _("Kiron ve Lilith")),
        ("evler", _("Evler")) if time_known else None,
        ("denge", _("Denge")),
    ]
    return [{"id": i, "label": label} for i, label in filter(None, items)]


def birth_line(person) -> str:
    """Date · time · place (e.g. 15.06.1985 · 14:30 · İzmir), so readers can check the input."""
    if person.time_accuracy == TimeAccuracy.UNKNOWN:
        time = _("saat bilinmiyor")
    elif person.time_accuracy == TimeAccuracy.APPROX:
        time = _("%(time)s civarı") % {"time": f"{person.birth_time:%H:%M}"}
    else:
        time = f"{person.birth_time:%H:%M}"
    return " · ".join([f"{person.birth_date:%d.%m.%Y}", time, person.place_label])


def reading_context(member: ChartMember, natal: PersonNatal) -> dict:
    result = natal.result
    texts = load_texts(needed_keys(result))
    reader = Reader(result, texts, _changing(natal.uncertainty))
    time_known = natal.time_known
    aspects = aspect_cards(reader)
    aspect_main, aspect_more = split_aspects(aspects)
    groups = [
        {"title": title, "note": note, "cards": [reader.card(k) for k in keys if k in result["bodies"]]}
        for title, note, keys in PLANET_GROUPS
    ]
    return {
        "person": member.person,
        "natal": natal,
        "result": result,
        "birth_line": birth_line(member.person),
        "time_known": time_known,
        "time_certain": natal.time_certain,
        "sections": sections(time_known, bool(aspects)),
        "big_three": big_three(reader),
        "ruler": chart_ruler(reader),
        "planet_groups": groups,
        "aspect_cards": aspects,
        "aspect_main": aspect_main,
        "aspect_more": aspect_more,
        "angle_cards": [reader.angle_card(k) for k in ("asc", "mc")] if result["angles"] else [],
        "nodes": nodes(reader),
        "money": money(reader),
        "point_cards": [reader.card(k) for k in ("chiron", "lilith") if k in result["bodies"]],
        "houses": house_cards(reader),
        "balance": balance(reader),
        "wheel_names": L.wheel_names(),
        "wheel_titles": body_titles(result),
        # The reading's wheel shows where things are; aspect lines stay on the technical view.
        "wheel_aspects": [],
        "in_review": any(t.in_review for t in texts.values()),
    }

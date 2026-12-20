"""Turkish terminology for the tarot engine's language-neutral keys.

Card slugs are permanent (``/tarot/kartlar/<slug>/``): readings link to card pages
without a query, so a slug may never change once published.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from .engine import deck as D
from .engine import patterns as P
from .engine import spreads as S


@dataclass(frozen=True)
class Term:
    label: str | Promise
    slug: str = ""

    def __str__(self) -> str:
        return str(self.label)


def label(vocabulary: dict, key) -> str:
    term = vocabulary.get(key)
    return str(term) if term is not None else str(key)


# --- cards -------------------------------------------------------------------------
MAJORS: dict[str, Term] = {
    "fool": Term(_("Deli"), "deli"),
    "magician": Term(_("Büyücü"), "buyucu"),
    "high_priestess": Term(_("Azize"), "azize"),
    "empress": Term(_("İmparatoriçe"), "imparatorice"),
    "emperor": Term(_("İmparator"), "imparator"),
    "hierophant": Term(_("Aziz"), "aziz"),
    "lovers": Term(_("Âşıklar"), "asiklar"),
    "chariot": Term(_("Savaş Arabası"), "savas-arabasi"),
    "strength": Term(_("Güç"), "guc"),
    "hermit": Term(_("Ermiş"), "ermis"),
    "wheel_of_fortune": Term(_("Kader Çarkı"), "kader-carki"),
    "justice": Term(_("Adalet"), "adalet"),
    "hanged_man": Term(_("Asılan Adam"), "asilan-adam"),
    "death": Term(_("Ölüm"), "olum"),
    "temperance": Term(_("Denge"), "denge"),
    "devil": Term(_("Şeytan"), "seytan"),
    "tower": Term(_("Kule"), "kule"),
    "star": Term(_("Yıldız"), "yildiz"),
    "moon": Term(_("Ay"), "ay"),
    "sun": Term(_("Güneş"), "gunes"),
    "judgement": Term(_("Yargı"), "yargi"),
    "world": Term(_("Dünya"), "dunya"),
}
#: Suit names as a group ("Kupalar") and as the first word of a card name ("Kupa Ası").
SUITS: dict[str, Term] = {
    "wands": Term(_("Asalar"), "asa"),
    "cups": Term(_("Kupalar"), "kupa"),
    "swords": Term(_("Kılıçlar"), "kilic"),
    "pentacles": Term(_("Tılsımlar"), "tilsim"),
}
SUIT_NAMES: dict[str, Promise] = {
    "wands": _("Asa"),
    "cups": _("Kupa"),
    "swords": _("Kılıç"),
    "pentacles": _("Tılsım"),
}
RANKS: dict[int, Term] = {
    1: Term(_("Ası"), "asi"),
    2: Term(_("İkilisi"), "ikilisi"),
    3: Term(_("Üçlüsü"), "uclusu"),
    4: Term(_("Dörtlüsü"), "dortlusu"),
    5: Term(_("Beşlisi"), "beslisi"),
    6: Term(_("Altılısı"), "altilisi"),
    7: Term(_("Yedilisi"), "yedilisi"),
    8: Term(_("Sekizlisi"), "sekizlisi"),
    9: Term(_("Dokuzlusu"), "dokuzlusu"),
    10: Term(_("Onlusu"), "onlusu"),
    11: Term(_("Prensi"), "prensi"),
    12: Term(_("Şövalyesi"), "sovalyesi"),
    13: Term(_("Kraliçesi"), "kralicesi"),
    14: Term(_("Kralı"), "krali"),
}
#: Rank as a plain word, for pattern titles ("Aslar", "Üçlüler").
RANK_GROUPS: dict[int, Promise] = {
    1: _("Aslar"),
    2: _("İkililer"),
    3: _("Üçlüler"),
    4: _("Dörtlüler"),
    5: _("Beşliler"),
    6: _("Altılılar"),
    7: _("Yedililer"),
    8: _("Sekizliler"),
    9: _("Dokuzlular"),
    10: _("Onlular"),
}
ARCANA: dict[str, Term] = {
    D.MAJOR: Term(_("Büyük Arkana")),
    D.MINOR: Term(_("Küçük Arkana")),
}
ELEMENTS: dict[str, Term] = {
    "fire": Term(_("Ateş")),
    "water": Term(_("Su")),
    "air": Term(_("Hava")),
    "earth": Term(_("Toprak")),
}

#: Golden Dawn correspondences of the major cards (``deck.Card.astro``). The tarot module keeps
#: its own words so it runs without the astrology module; the keys are the same.
SIGNS: dict[str, Term] = {
    "aries": Term(_("Koç")),
    "taurus": Term(_("Boğa")),
    "gemini": Term(_("İkizler")),
    "cancer": Term(_("Yengeç")),
    "leo": Term(_("Aslan")),
    "virgo": Term(_("Başak")),
    "libra": Term(_("Terazi")),
    "scorpio": Term(_("Akrep")),
    "sagittarius": Term(_("Yay")),
    "capricorn": Term(_("Oğlak")),
    "aquarius": Term(_("Kova")),
    "pisces": Term(_("Balık")),
}
PLANETS: dict[str, Term] = {
    "sun": Term(_("Güneş")),
    "moon": Term(_("Ay")),
    "mercury": Term(_("Merkür")),
    "venus": Term(_("Venüs")),
    "mars": Term(_("Mars")),
    "jupiter": Term(_("Jüpiter")),
    "saturn": Term(_("Satürn")),
}


def astro_label(value: str) -> str:
    """``sign:aries`` → "Koç (burç)", ``planet:moon`` → "Ay (gezegen)", ``element:air`` → "Hava (element)"."""
    kind, _sep, key = value.partition(":")
    if kind == "sign":
        return _("%(name)s (burç)") % {"name": label(SIGNS, key)}
    if kind == "planet":
        return _("%(name)s (gezegen)") % {"name": label(PLANETS, key)}
    if kind == "element":
        return _("%(name)s (element)") % {"name": label(ELEMENTS, key)}
    return value


def card_name(key: str) -> str:
    c = D.card(key)
    if c.is_major:
        return str(MAJORS[c.name])
    return _("%(suit)s %(rank)s") % {"suit": SUIT_NAMES[c.suit], "rank": RANKS[c.number]}


def card_slug(key: str) -> str:
    c = D.card(key)
    if c.is_major:
        return MAJORS[c.name].slug
    return f"{SUITS[c.suit].slug}-{RANKS[c.number].slug}"


def card_numeral(key: str) -> str:
    """Roman numeral shown on a major card ("0" for the Fool); empty for minor cards."""
    c = D.card(key)
    if not c.is_major:
        return ""
    if c.number == 0:
        return "0"
    numerals = ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
    n, out = c.number, ""
    for value, numeral in numerals:
        while n >= value:
            out, n = out + numeral, n - value
    return out


# --- readings ----------------------------------------------------------------------
GENERAL, LOVE, CAREER = "general", "love", "career"
TOPICS: dict[str, Term] = {
    GENERAL: Term(_("Genel")),
    LOVE: Term(_("Aşk ve ilişkiler")),
    CAREER: Term(_("Kariyer ve para")),
}
UPRIGHT, REVERSED = "upright", "reversed"
ORIENTATIONS: dict[str, Term] = {
    UPRIGHT: Term(_("Düz")),
    REVERSED: Term(_("Ters")),
}

SPREADS: dict[str, Term] = {
    S.DAILY: Term(_("Günün kartı"), "gunun-karti"),
    S.THREE: Term(_("Üç kart"), "uc-kart"),
    S.CELTIC: Term(_("Kelt Haçı"), "kelt-haci"),
    S.RELATIONSHIP: Term(_("İlişki açılımı"), "iliski"),
}
POSITIONS: dict[str, dict[str, Term]] = {
    S.DAILY: {"card": Term(_("Günün kartı"))},
    S.THREE: {
        "past": Term(_("Geçmiş")),
        "present": Term(_("Şimdi")),
        "future": Term(_("Gelecek")),
    },
    S.CELTIC: {
        "present": Term(_("Şu anki durum")),
        "challenge": Term(_("Engel")),
        "foundation": Term(_("Temel")),
        "past": Term(_("Yakın geçmiş")),
        "crown": Term(_("Hedef")),
        "near_future": Term(_("Yakın gelecek")),
        "self": Term(_("Siz")),
        "environment": Term(_("Çevreniz")),
        "hopes_fears": Term(_("Umutlar ve korkular")),
        "outcome": Term(_("Olası sonuç")),
    },
    S.RELATIONSHIP: {
        "you": Term(_("Siz")),
        "partner": Term(_("O")),
        "bond": Term(_("Aranızdaki bağ")),
        "challenge": Term(_("Zorluk")),
        "potential": Term(_("Potansiyel")),
    },
}


def position_name(spread_key: str, position: str) -> str:
    return label(POSITIONS.get(spread_key, {}), position)


def pattern_title(key: str) -> str:
    kind, _sep, value = key.partition(":")
    if key == P.MAJORS_MANY:
        return str(_("Büyük Arkana ağırlıkta"))
    if key == P.MAJORS_NONE:
        return str(_("Hiç Büyük Arkana yok"))
    if key == P.COURT_MANY:
        return str(_("Saray kartları ağırlıkta"))
    if key == P.REVERSED_MANY:
        return str(_("Ters kartlar ağırlıkta"))
    if kind == "suit":
        return _("%(suit)s baskın") % {"suit": SUITS[value]}
    if kind == "rank":
        return _("%(group)s tekrar ediyor") % {"group": RANK_GROUPS[int(value)]}
    raise ValueError(key)  # pragma: no cover - patterns builds every key

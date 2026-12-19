"""Turkish terminology for the astrology engine's language-neutral keys."""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from .wheel.svg import BODY_GLYPHS, SIGN_GLYPHS


@dataclass(frozen=True)
class Term:
    label: str | Promise
    symbol: str = ""

    def __str__(self) -> str:
        return str(self.label)


def _with_glyphs(labels: dict[str, Promise], glyphs: dict[str, str]) -> dict[str, Term]:
    return {key: Term(label, glyphs.get(key, "")) for key, label in labels.items()}


SIGNS: dict[str, Term] = _with_glyphs(
    {
        "aries": _("Koç"),
        "taurus": _("Boğa"),
        "gemini": _("İkizler"),
        "cancer": _("Yengeç"),
        "leo": _("Aslan"),
        "virgo": _("Başak"),
        "libra": _("Terazi"),
        "scorpio": _("Akrep"),
        "sagittarius": _("Yay"),
        "capricorn": _("Oğlak"),
        "aquarius": _("Kova"),
        "pisces": _("Balık"),
    },
    SIGN_GLYPHS,
)

BODIES: dict[str, Term] = _with_glyphs(
    {
        "sun": _("Güneş"),
        "moon": _("Ay"),
        "mercury": _("Merkür"),
        "venus": _("Venüs"),
        "mars": _("Mars"),
        "jupiter": _("Jüpiter"),
        "saturn": _("Satürn"),
        "uranus": _("Uranüs"),
        "neptune": _("Neptün"),
        "pluto": _("Plüton"),
        "north_node": _("Kuzey Ay Düğümü"),
        "south_node": _("Güney Ay Düğümü"),
        "chiron": _("Kiron"),
        "lilith": _("Lilith (Kara Ay)"),
    },
    BODY_GLYPHS,
)

ANGLES: dict[str, Term] = {
    "asc": Term(_("Yükselen"), "ASC"),
    "mc": Term(_("Tepe noktası"), "MC"),
    "dsc": Term(_("Alçalan"), "DSC"),
    "ic": Term(_("Dip noktası"), "IC"),
}

ASPECTS: dict[str, Term] = {
    "conjunction": Term(_("Kavuşum"), "☌"),
    "opposition": Term(_("Karşıtlık"), "☍"),
    "trine": Term(_("Üçgen"), "△"),
    "square": Term(_("Kare"), "□"),
    "sextile": Term(_("Altmışlık"), "⚹"),
    "quincunx": Term(_("Yüzellilik"), "⚻"),
    "semisextile": Term(_("Otuzluk"), "⚺"),
    "semisquare": Term(_("Yarım kare"), "∠"),
    "sesquiquadrate": Term(_("Bir buçuk kare"), "⚼"),
    "quintile": Term(_("Beşte bir"), "Q"),
    "biquintile": Term(_("Beşte iki"), "bQ"),
}

ELEMENTS: dict[str, Term] = {
    "fire": Term(_("Ateş")),
    "earth": Term(_("Toprak")),
    "air": Term(_("Hava")),
    "water": Term(_("Su")),
}
MODALITIES: dict[str, Term] = {
    "cardinal": Term(_("Öncü")),
    "fixed": Term(_("Sabit")),
    "mutable": Term(_("Değişken")),
}
DIGNITIES: dict[str, Term] = {
    "domicile": Term(_("Yönetim (evinde)")),
    "exaltation": Term(_("Yücelim")),
    "detriment": Term(_("Zarar")),
    "fall": Term(_("Düşüş")),
}
HOUSE_SYSTEMS: dict[str, Term] = {
    "placidus": Term(_("Placidus")),
    "porphyry": Term(_("Porphyry")),
    "equal": Term(_("Eşit ev")),
    "whole_sign": Term(_("Tam burç")),
}
TONES: dict[str, Term] = {
    "soft": Term(_("Uyumlu")),
    "hard": Term(_("Gergin")),
    "blend": Term(_("Kavuşum")),
}
#: How a pair's tone reads in titles: "Güneş – Ay · uyumlu açı".
PAIR_TONES: dict[str, Term] = {
    "blend": Term(_("kavuşum")),
    "soft": Term(_("uyumlu açı")),
    "hard": Term(_("gergin açı")),
}
HEMISPHERES: dict[str, Term] = {
    "above": Term(_("Ufkun üstü")),
    "below": Term(_("Ufkun altı")),
    "east": Term(_("Doğu (Yükselen tarafı)")),
    "west": Term(_("Batı (Alçalan tarafı)")),
}


def label(vocabulary: dict[str, Term], key, default: str = "") -> str:
    term = vocabulary.get(str(key))
    return str(term) if term is not None else (default or str(key))


def name_of(key: str) -> str:
    """Display name of any chart key: a body, an angle, a sign or an aspect."""
    for vocabulary in (BODIES, ANGLES, SIGNS, ASPECTS):
        if key in vocabulary:
            return str(vocabulary[key])
    return key


def wheel_names() -> dict[str, str]:
    return {key: name_of(key) for vocabulary in (BODIES, ANGLES, SIGNS, ASPECTS) for key in vocabulary}


#: Everything that has its own reading text: the bodies plus the Ascendant and the Midheaven.
TEXT_BODIES: dict[str, Term] = {**BODIES, "asc": ANGLES["asc"], "mc": ANGLES["mc"]}

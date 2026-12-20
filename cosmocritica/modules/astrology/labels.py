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


# --- synastry ---------------------------------------------------------------------------

#: The six life areas of a synastry reading, and the question each answers.
AREAS: dict[str, Term] = {
    "moods": Term(_("Ruh halleri ve duygular")),
    "love": Term(_("Aşk ve zevk")),
    "identity": Term(_("Temel kimlikler")),
    "mind": Term(_("Akıl ve iletişim")),
    "luck": Term(_("Şans ve fırsatlar")),
    "duty": Term(_("Sorumluluk duygusu")),
}
AREA_QUESTIONS: dict[str, Term] = {
    "moods": Term(_("Birbirinizin yanında ne kadar rahat, güvende ve anlaşılmış hissediyorsunuz?")),
    "love": Term(_("Çekim, şefkat, tutku ve birlikte keyif alma biçiminiz.")),
    "identity": Term(_("Özünüz ve dışa yansıyan tarzınız birbirini nasıl karşılıyor?")),
    "mind": Term(_("Nasıl konuşuyor, tartışıyor ve birbirinizi anlıyorsunuz?")),
    "luck": Term(_("Birlikte ne kadar büyüyor, birbirinize hangi kapıları açıyorsunuz?")),
    "duty": Term(_("Bağlılık, güven, sınırlar ve ilişkinin kalıcılığı.")),
}
#: Which points each area reads, in plain words.
AREA_POINTS: dict[str, Term] = {
    "moods": Term(_("Ay’ın temasları")),
    "love": Term(_("Venüs ve Mars’ın temasları")),
    "identity": Term(_("Güneş ve yükselenin temasları")),
    "mind": Term(_("Merkür’ün temasları")),
    "luck": Term(_("Jüpiter’in temasları")),
    "duty": Term(_("Satürn’ün temasları")),
}
AREA_BANDS: dict[str, Term] = {
    "high": Term(_("Akıcı")),
    "mid": Term(_("Dengeli")),
    "low": Term(_("Emek istiyor")),
    "quiet": Term(_("Sakin")),
}
HARMONY_BANDS: dict[str, Term] = {
    "high": Term(_("Uyum ağır basıyor")),
    "mid": Term(_("Uyum ve gerilim dengede")),
    "low": Term(_("Gerilim ağır basıyor")),
}
#: How much the two charts touch (total weight of the scored contacts).
INTENSITIES: dict[str, Term] = {
    "light": Term(_("Hafif")),
    "moderate": Term(_("Orta")),
    "strong": Term(_("Güçlü")),
    "intense": Term(_("Çok yoğun")),
}
INTENSITY_NOTES: dict[str, Term] = {
    "light": Term(
        _("Haritalarınız birbirine az noktadan dokunuyor; ilişki zamanla ve ortak deneyimle derinleşir.")
    ),
    "moderate": Term(_("Haritalarınız birbirine çoğu çift kadar dokunuyor.")),
    "strong": Term(
        _(
            "Haritalarınız birbirine pek çok noktadan dokunuyor; birbirinizi kolay kolay görmezden gelemezsiniz."
        )
    ),
    "intense": Term(
        _("Haritalarınız birbirine olağanüstü sık dokunuyor; bu ilişki ikiniz için de yoğun ve belirleyici.")
    ),
}
#: "Ayşe’nin Ay’ı": a point as someone's, after the owner's genitive.
OWNED: dict[str, Term] = {
    "sun": Term(_("Güneş’i")),
    "moon": Term(_("Ay’ı")),
    "mercury": Term(_("Merkür’ü")),
    "venus": Term(_("Venüs’ü")),
    "mars": Term(_("Mars’ı")),
    "jupiter": Term(_("Jüpiter’i")),
    "saturn": Term(_("Satürn’ü")),
    "uranus": Term(_("Uranüs’ü")),
    "neptune": Term(_("Neptün’ü")),
    "pluto": Term(_("Plüton’u")),
    "asc": Term(_("yükseleni")),
}


# --- daily transits ----------------------------------------------------------------------

#: "Venüs ve Güneş’iniz": a natal point as the reader's own, mid-sentence.
YOUR: dict[str, Term] = {
    "sun": Term(_("Güneş’iniz")),
    "moon": Term(_("Ay’ınız")),
    "mercury": Term(_("Merkür’ünüz")),
    "venus": Term(_("Venüs’ünüz")),
    "mars": Term(_("Mars’ınız")),
    "jupiter": Term(_("Jüpiter’iniz")),
    "saturn": Term(_("Satürn’ünüz")),
    "uranus": Term(_("Uranüs’ünüz")),
    "neptune": Term(_("Neptün’ünüz")),
    "pluto": Term(_("Plüton’unuz")),
    "asc": Term(_("yükseleniniz")),
    "mc": Term(_("tepe noktanız (MC)")),
}
PHASES: dict[str, Term] = {
    "new_moon": Term(_("Yeni Ay")),
    "first_quarter": Term(_("İlk dördün")),
    "full_moon": Term(_("Dolunay")),
    "last_quarter": Term(_("Son dördün")),
}
#: A planet's station, after its name: "Merkür geri harekete başlıyor".
STATIONS: dict[str, Term] = {
    "retro": Term(_("geri harekete başlıyor")),
    "direct": Term(_("düz harekete dönüyor")),
}
#: A day's tone on the calendar.
DAY_TONES: dict[str, Term] = {
    "flow": Term(_("Akıcı")),
    "mixed": Term(_("Karışık")),
    "tense": Term(_("Gergin")),
    "quiet": Term(_("Sakin")),
}

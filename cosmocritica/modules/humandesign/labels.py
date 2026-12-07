"""Turkish terminology for the engine's language-neutral keys.

One place decides how each key is *called* (label) and where its knowledge-base
page lives (slug). Slugs are permanent: chart pages build KB links from them
without a database query, and the KB structure sync creates rows with them.
Longer explanations belong in the knowledge base, not here.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from .engine.data.crosses import CROSSES
from .engine.data.types import LINE_ARCHETYPES, PROFILES


@dataclass(frozen=True)
class Term:
    label: str | Promise
    slug: str = ""
    symbol: str = ""

    def __str__(self) -> str:
        return str(self.label)


# --- type & its traits -----------------------------------------------------------
TYPES: dict[str, Term] = {
    "manifestor": Term(_("Manifestör"), "manifestor"),
    "generator": Term(_("Jeneratör"), "jenerator"),
    "manifesting_generator": Term(_("Manifeste Eden Jeneratör"), "manifeste-eden-jenerator"),
    "projector": Term(_("Projektör"), "projektor"),
    "reflector": Term(_("Reflektör"), "reflektor"),
}
PROJECTOR_KINDS: dict[str, Term] = {
    "mental": Term(_("Mental projektör")),
    "energy": Term(_("Enerji projektörü")),
    "classic": Term(_("Klasik projektör")),
}
STRATEGIES: dict[str, Term] = {
    "respond": Term(_("Yanıt vermek")),
    "respond_then_inform": Term(_("Yanıt vermek, sonra bilgilendirmek")),
    "inform": Term(_("Harekete geçmeden önce bilgilendirmek")),
    "wait_for_invitation": Term(_("Daveti beklemek")),
    "wait_lunar_cycle": Term(_("Bir ay döngüsü beklemek")),
}
SIGNATURES: dict[str, Term] = {
    "satisfaction": Term(_("Tatmin")),
    "peace": Term(_("Huzur")),
    "success": Term(_("Başarı")),
    "surprise": Term(_("Sürpriz")),
}
NOT_SELF: dict[str, Term] = {
    "frustration": Term(_("Hüsran")),
    "frustration_anger": Term(_("Hüsran ve öfke")),
    "anger": Term(_("Öfke")),
    "bitterness": Term(_("Burukluk")),
    "disappointment": Term(_("Hayal kırıklığı")),
}

# --- authority ---------------------------------------------------------------------
AUTHORITIES: dict[str, Term] = {
    "emotional": Term(_("Duygusal otorite"), "duygusal"),
    "sacral": Term(_("Sakral otorite"), "sakral"),
    "splenic": Term(_("Dalak otoritesi"), "dalak"),
    "ego_manifested": Term(_("Ego otoritesi (manifeste)"), "ego-manifeste"),
    "ego_projected": Term(_("Ego otoritesi (projekte)"), "ego-projekte"),
    "self_projected": Term(_("Öz-projekte otorite"), "oz-projekte"),
    "mental": Term(_("Mental otorite (dış otorite)"), "mental"),
    "lunar": Term(_("Ay otoritesi"), "ay"),
}

# --- centres -----------------------------------------------------------------------
CENTERS: dict[str, Term] = {
    "head": Term(_("Baş"), "bas"),
    "ajna": Term(_("Ajna"), "ajna"),
    "throat": Term(_("Boğaz"), "bogaz"),
    "g": Term(_("G merkezi"), "g-merkezi"),
    "heart": Term(_("Kalp (Ego)"), "kalp"),
    "spleen": Term(_("Dalak"), "dalak"),
    "solar_plexus": Term(_("Solar Pleksus"), "solar-pleksus"),
    "sacral": Term(_("Sakral"), "sakral"),
    "root": Term(_("Kök"), "kok"),
}
CENTER_STATES: dict[str, Term] = {
    "defined": Term(_("Tanımlı")),
    "undefined": Term(_("Tanımsız")),
    "open": Term(_("Açık")),
}
CENTER_GROUPS: dict[str, Term] = {
    "pressure": Term(_("Baskı merkezi")),
    "awareness": Term(_("Farkındalık merkezi")),
    "motor": Term(_("Motor merkezi")),
    "identity": Term(_("Kimlik merkezi")),
    "manifestation": Term(_("Dışavurum merkezi")),
}

# --- profile & lines ---------------------------------------------------------------
LINES: dict[int, Term] = {
    1: Term(_("Araştırmacı"), "1"),
    2: Term(_("Münzevi"), "2"),
    3: Term(_("Şehit"), "3"),
    4: Term(_("Fırsatçı"), "4"),
    5: Term(_("Heretik"), "5"),
    6: Term(_("Rol model"), "6"),
}
assert set(LINES) == set(LINE_ARCHETYPES)

ANGLES: dict[str, Term] = {
    "R": Term(_("Sağ açı"), "rax"),
    "J": Term(_("Yan yana (jukstapozisyon)"), "jxt"),
    "L": Term(_("Sol açı"), "lax"),
}
CROSS_ANGLES: dict[str, Term] = {
    "R": Term(_("Sağ Açılı Haç")),
    "J": Term(_("Yan Yana Haç")),
    "L": Term(_("Sol Açılı Haç")),
}
PROFILE_GROUPS: dict[str, Term] = {
    "personal": Term(_("Kişisel kader")),
    "transpersonal": Term(_("Ötekilerle örülü kader")),
    "fixed_fate": Term(_("Sabit kader")),
}


def profile_term(profile: str) -> Term:
    """'1/3' → 'Araştırmacı / Şehit' with slug '1-3'."""
    p, d = (int(x) for x in profile.split("/"))
    return Term(f"{profile} {LINES[p]} / {LINES[d]}", f"{p}-{d}")


PROFILE_KEYS: tuple[str, ...] = tuple(f"{p}/{d}" for p, d in PROFILES)

# --- definition --------------------------------------------------------------------
DEFINITIONS: dict[str, Term] = {
    "none": Term(_("Tanım yok"), "tanim-yok"),
    "single": Term(_("Tekli tanım"), "tekli"),
    "split": Term(_("Bölünmüş tanım"), "bolunmus"),
    "triple_split": Term(_("Üçlü bölünme"), "uclu-bolunme"),
    "quadruple_split": Term(_("Dörtlü bölünme"), "dortlu-bolunme"),
}
SPLIT_KINDS: dict[str, Term] = {
    "simple": Term(_("basit bölünme")),
    "wide": Term(_("geniş bölünme")),
}

# --- channels, circuits, quarters --------------------------------------------------
CHANNEL_TYPES: dict[str, Term] = {
    "projected": Term(_("Projekte")),
    "generated": Term(_("Jenere")),
    "manifested": Term(_("Manifeste")),
    "manifesting_generated": Term(_("Manifeste eden jenere")),
}
#: Circuit groups first (parents), then circuits. "integration" is both a group and its only circuit.
CIRCUITS: dict[str, Term] = {
    "individual": Term(_("Bireysel devre grubu"), "bireysel"),
    "collective": Term(_("Kolektif devre grubu"), "kolektif"),
    "tribal": Term(_("Kabile devre grubu"), "kabile"),
    "integration": Term(_("Bütünleşme devresi"), "butunlesme"),
    "knowing": Term(_("Bilme devresi"), "bilme"),
    "centering": Term(_("Merkezlenme devresi"), "merkezlenme"),
    "understanding": Term(_("Anlama (mantık) devresi"), "anlama"),
    "sensing": Term(_("Algılama (soyut) devresi"), "algilama"),
    "ego": Term(_("Ego devresi"), "ego"),
    "defense": Term(_("Savunma devresi"), "savunma"),
}
CIRCUIT_PARENTS: dict[str, str] = {
    "knowing": "individual",
    "centering": "individual",
    "understanding": "collective",
    "sensing": "collective",
    "ego": "tribal",
    "defense": "tribal",
}
CIRCUIT_GROUP_KEYS: tuple[str, ...] = ("individual", "collective", "tribal", "integration")

QUARTERS: dict[str, Term] = {
    "initiation": Term(_("İnisiyasyon çeyreği"), "inisiyasyon"),
    "civilization": Term(_("Medeniyet çeyreği"), "medeniyet"),
    "duality": Term(_("Dualite çeyreği"), "dualite"),
    "mutation": Term(_("Mutasyon çeyreği"), "mutasyon"),
}

# --- planets -----------------------------------------------------------------------
PLANETS: dict[str, Term] = {
    "sun": Term(_("Güneş"), "gunes", "☉"),
    "earth": Term(_("Dünya"), "dunya", "⊕"),
    "north_node": Term(_("Kuzey Ay Düğümü"), "kuzey-ay-dugumu", "☊"),
    "south_node": Term(_("Güney Ay Düğümü"), "guney-ay-dugumu", "☋"),
    "moon": Term(_("Ay"), "ay", "☽"),
    "mercury": Term(_("Merkür"), "merkur", "☿"),
    "venus": Term(_("Venüs"), "venus", "♀"),
    "mars": Term(_("Mars"), "mars", "♂"),
    "jupiter": Term(_("Jüpiter"), "jupiter", "♃"),
    "saturn": Term(_("Satürn"), "saturn", "♄"),
    "uranus": Term(_("Uranüs"), "uranus", "♅"),
    "neptune": Term(_("Neptün"), "neptun", "♆"),
    "pluto": Term(_("Plüton"), "pluton", "♇"),
}
SIDES: dict[str, Term] = {
    "personality": Term(_("Kişilik (bilinçli)")),
    "design": Term(_("Tasarım (bilinçdışı)")),
}
FIXING: dict[str, Term] = {
    "exalted": Term(_("Yücelme"), symbol="▲"),
    "detriment": Term(_("Düşüş"), symbol="▼"),
    "juxtaposed": Term(_("Yücelme ve düşüş"), symbol="✱"),
}

# --- variables -----------------------------------------------------------------------
VARIABLES: dict[str, Term] = {
    "determination": Term(_("Belirlenim (beslenme)"), "belirlenim"),
    "environment": Term(_("Ortam"), "ortam"),
    "motivation": Term(_("Motivasyon"), "motivasyon"),
    "perspective": Term(_("Perspektif (bakış)"), "perspektif"),
    "cognition": Term(_("Biliş"), "bilis"),
    "sense": Term(_("His"), "his"),
}
#: Variable → colour/tone kind → label. Anchors on the variable page use the slugified key.
VARIABLE_KINDS: dict[str, dict[str, Term]] = {
    "determination": {
        "appetite": Term(_("İştah")),
        "taste": Term(pgettext_lazy("determination", "Tat")),
        "thirst": Term(_("Susuzluk")),
        "touch": Term(pgettext_lazy("determination", "Dokunma")),
        "sound": Term(_("Ses")),
        "light": Term(_("Işık")),
    },
    "environment": {
        "caves": Term(_("Mağaralar")),
        "markets": Term(_("Pazarlar")),
        "kitchens": Term(_("Mutfaklar")),
        "mountains": Term(_("Dağlar")),
        "valleys": Term(_("Vadiler")),
        "shores": Term(_("Kıyılar")),
    },
    "motivation": {
        "fear": Term(_("Korku")),
        "hope": Term(_("Umut")),
        "desire": Term(_("Arzu")),
        "need": Term(_("İhtiyaç")),
        "guilt": Term(_("Suçluluk")),
        "innocence": Term(_("Masumiyet")),
    },
    "perspective": {
        "survival": Term(_("Hayatta kalma")),
        "possibility": Term(_("Olasılık")),
        "power": Term(_("Güç")),
        "wanting": Term(_("İsteme")),
        "probability": Term(_("İhtimal")),
        "personal": Term(_("Kişisel")),
    },
    "cognition": {
        "smell": Term(_("Koku")),
        "taste": Term(pgettext_lazy("cognition", "Tat")),
        "outer_vision": Term(_("Dış görü")),
        "inner_vision": Term(_("İç görü")),
        "feeling": Term(_("Hissetme")),
        "touch": Term(pgettext_lazy("cognition", "Dokunma")),
    },
    "sense": {
        "security": Term(_("Güvenlik")),
        "uncertainty": Term(_("Belirsizlik")),
        "action": Term(_("Eylem")),
        "meditation": Term(_("Meditasyon")),
        "judgment": Term(_("Yargı")),
        "acceptance": Term(_("Kabul")),
    },
}
VARIANTS: dict[str, Term] = {
    "consecutive": Term(_("ardışık")),
    "alternating": Term(_("dönüşümlü")),
    "open": Term(_("açık")),
    "closed": Term(_("kapalı")),
    "hot": Term(_("sıcak")),
    "cold": Term(_("soğuk")),
    "calm": Term(_("sakin")),
    "nervous": Term(_("gergin")),
    "high": Term(_("yüksek")),
    "low": Term(_("alçak")),
    "direct": Term(_("doğrudan")),
    "indirect": Term(_("dolaylı")),
    "selective": Term(_("seçici")),
    "blending": Term(_("karışan")),
    "internal": Term(_("iç")),
    "external": Term(_("dış")),
    "wet": Term(_("ıslak")),
    "dry": Term(_("kuru")),
    "active": Term(_("aktif")),
    "passive": Term(_("pasif")),
    "narrow": Term(_("dar")),
    "wide": Term(_("geniş")),
    "natural": Term(_("doğal")),
    "artificial": Term(_("yapay")),
}
ORIENTATIONS: dict[str, Term] = {
    "left": Term(_("sol")),
    "right": Term(_("sağ")),
    "active": Term(_("aktif")),
    "passive": Term(_("pasif")),
    "observed": Term(_("gözlenen")),
    "observing": Term(_("gözlemleyen")),
    "strategic": Term(_("stratejik")),
    "receptive": Term(_("alıcı")),
    "focused": Term(_("odaklı")),
    "peripheral": Term(_("çevresel")),
}

# --- composite & penta ---------------------------------------------------------------
CONNECTIONS: dict[str, Term] = {
    "electromagnetic": Term(_("Elektromanyetik"), "elektromanyetik"),
    "companionship": Term(_("Arkadaşlık"), "arkadaslik"),
    "dominance": Term(_("Baskınlık"), "baskinlik"),
    "compromise": Term(_("Uzlaşma"), "uzlasma"),
}
PENTA_ZONES: dict[str, Term] = {
    "upper": Term(_("Üst penta (G – Boğaz)")),
    "lower": Term(_("Alt penta (G – Sakral)")),
}

#: Glossary entries created by the structure sync because chart pages link to them.
GLOSSARY: dict[str, Term] = {
    **CONNECTIONS,
    "hanging_gate": Term(_("Asılı kapı"), "asili-kapi"),
    "bridge_gate": Term(_("Köprü kapı"), "kopru-kapi"),
    "fixing": Term(_("Yücelme ve düşüş"), "yucelme-ve-dusus"),
    "personality": Term(_("Kişilik"), "kisilik"),
    "design": Term(_("Tasarım"), "tasarim"),
    "transit": Term(_("Transit"), "transit"),
    "composite": Term(_("Kompozit (bağlantı) haritası"), "kompozit"),
    "not_self": Term(_("Benlik-dışı"), "benlik-disi"),
}


# --- crosses ---------------------------------------------------------------------------
def cross_family_key(angle: str, family_en: str) -> str:
    """('R', 'The Sphinx') → 'rax-sphinx' (a family name can recur under another angle)."""
    return f"{ANGLES[angle].slug}-{slugify(family_en.removeprefix('The '))}"


def cross_slug(key: str) -> str:
    """'R-12' → 'rax-12'."""
    angle, _sep, gate = key.partition("-")
    return f"{ANGLES[angle].slug}-{gate}"


#: Incarnation-cross family names (the source tables are in English).
CROSS_FAMILY_NAMES: dict[str, Promise | str] = {
    "Alertness": _("Uyanıklık"),
    "Alignment": _("Hizalanma"),
    "Ambition": _("Hırs"),
    "Articulation": _("Dile Getirme"),
    "Assimilation": _("Özümseme"),
    "Bargains": _("Pazarlıklar"),
    "Beginnings": _("Başlangıçlar"),
    "Behavior": _("Davranış"),
    "Caring": _("Özen"),
    "Commitment": _("Bağlılık"),
    "Completion": _("Tamamlanma"),
    "Conflict": _("Çatışma"),
    "Confrontation": _("Yüzleşme"),
    "Confusion": _("Kafa Karışıklığı"),
    "Consciousness": _("Bilinç"),
    "Conservation": _("Koruma"),
    "Contagion": _("Bulaşma"),
    "Contribution": _("Katkı"),
    "Control": _("Denetim"),
    "Correction": _("Düzeltme"),
    "Crisis": _("Kriz"),
    "Cycles": _("Döngüler"),
    "Dedication": _("Adanmışlık"),
    "Defiance": _("Meydan Okuma"),
    "Demands": _("Talepler"),
    "Denial": _("İnkâr"),
    "Depth": _("Derinlik"),
    "Detail": _("Ayrıntı"),
    "Distraction": _("Dikkat Dağınıklığı"),
    "Dominion": _("Hükümranlık"),
    "Doubts": _("Şüpheler"),
    "Duality": _("İkilik"),
    "Eden": _("Aden"),
    "Education": _("Eğitim"),
    "Empowering": _("Güçlendirme"),
    "Endeavor": _("Çaba"),
    "Experience": _("Deneyim"),
    "Experimentation": _("Deneme"),
    "Explanation": _("Açıklama"),
    "Extremes": _("Uç Noktalar"),
    "Fantasy": _("Fantezi"),
    "Fates": _("Kader"),
    "Focus": _("Odak"),
    "Formulization": _("Formülleştirme"),
    "Grace": _("Lütuf"),
    "Habits": _("Alışkanlıklar"),
    "Healing": _("Şifa"),
    "Ideas": _("Fikirler"),
    "Identification": _("Özdeşleşme"),
    "Incarnation": _("Enkarnasyon"),
    "Individualism": _("Bireycilik"),
    "Industry": _("Çalışkanlık"),
    "Influence": _("Etki"),
    "Informing": _("Bilgilendirme"),
    "Innocence": _("Masumiyet"),
    "Insight": _("İçgörü"),
    "Interaction": _("Etkileşim"),
    "Intuition": _("Sezgi"),
    "Laws": _("Yasalar"),
    "Limitation": _("Sınırlama"),
    "Listening": _("Dinleme"),
    "Masks": _("Maskeler"),
    "Maya": _("Maya"),
    "Migration": _("Göç"),
    "Moods": _("Ruh Hâlleri"),
    "Mutation": _("Mutasyon"),
    "Need": _("İhtiyaç"),
    "Obscuration": _("Gölgeleme"),
    "Opinions": _("Görüşler"),
    "Opposition": _("Karşıtlık"),
    "Oppression": _("Baskı"),
    "Penetration": _("Nüfuz"),
    "Planning": _("Planlama"),
    "Possession": _("Sahiplenme"),
    "Power": _("Güç"),
    "Prevention": _("Önleme"),
    "Principles": _("İlkeler"),
    "Provocation": _("Kışkırtma"),
    "Rationalization": _("Rasyonelleştirme"),
    "Refinement": _("İnceltme"),
    "Retreat": _("Geri Çekilme"),
    "Revolution": _("Devrim"),
    "Risks": _("Riskler"),
    "Rulership": _("Egemenlik"),
    "Self Expression": _("Kendini İfade"),
    "Separation": _("Ayrılık"),
    "Serendipity": _("Mutlu Rastlantı"),
    "Service": _("Hizmet"),
    "Shock": _("Şok"),
    "Spirit": _("Ruh"),
    "Stillness": _("Dinginlik"),
    "Stimulation": _("Uyarım"),
    "Strategy": _("Strateji"),
    "Tension": _("Gerilim"),
    "The Alpha": _("Alfa"),
    "The Clarion": _("Çağrı Borusu"),
    "The Driver": _("Sürücü"),
    "The Four Ways": _("Dört Yol"),
    "The Now": _("Şimdi"),
    "The Plane": _("Düzlem"),
    "The Sleeping Phoenix": _("Uyuyan Anka"),
    "The Sphinx": _("Sfenks"),
    "The Trickster": _("Düzenbaz"),
    "The Unexpected": _("Beklenmedik"),
    "The Vessel of Love": _("Sevgi Kabı"),
    "Thinking": _("Düşünme"),
    "Uncertainty": _("Belirsizlik"),
    "Upheaval": _("Altüst Oluş"),
    "Values": _("Değerler"),
    "Vitality": _("Canlılık"),
    "Wishes": _("Dilekler"),
}


def cross_family_name(family_en: str) -> str:
    return str(CROSS_FAMILY_NAMES.get(family_en, family_en))


def cross_title(angle: str, family_en: str, number: int | None) -> str:
    """('R', 'The Sphinx', 4) → 'Sağ Açılı Haç: Sfenks 4'."""
    suffix = f" {number}" if number else ""
    return f"{CROSS_ANGLES[angle]}: {cross_family_name(family_en)}{suffix}"


CROSS_KEYS: tuple[str, ...] = tuple(f"{row.angle}-{row.p_sun}" for row in CROSSES)


def label(vocabulary: dict, key, default: str = "") -> str:
    term = vocabulary.get(key)
    return str(term) if term is not None else (default or str(key))

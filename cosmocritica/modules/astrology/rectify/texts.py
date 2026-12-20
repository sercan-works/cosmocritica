"""Turkish wording for the rising-sign finder: marks, tellers, questions, explanations.

Original text written for this site. The engine keys stay language-neutral; everything
a person reads is here. Sentences are put together from fixed pieces (the ablative of
every mark is spelled out, so no suffix is guessed except after clock times).
"""

from __future__ import annotations

from datetime import time

from django.utils.translation import gettext_lazy as _

from ..engine.data.signs import SIGNS as SIGN_KEYS

MOMENTS = {
    "birth": _("Doğum"),
    "news": _("Doğum haberinin gelişi"),
    "labor": _("Sancıların başlaması"),
}
RELATIONS = {
    "after": _("şundan sonra"),
    "before": _("şundan önce"),
    "around": _("şu sırada, civarında"),
    "between": _("iki vakit arasında"),
    "during": _("günün şu bölümünde"),
}
MARKS = {
    "sabah_ezani": _("Sabah ezanı"),
    "first_light": _("Şafak (hava aydınlanıyordu)"),
    "sunrise": _("Gün doğumu"),
    "ogle_ezani": _("Öğle ezanı"),
    "ikindi_ezani": _("İkindi ezanı"),
    "sunset": _("Gün batımı"),
    "aksam_ezani": _("Akşam ezanı"),
    "dark": _("Hava kararması"),
    "yatsi_ezani": _("Yatsı ezanı"),
    "sahur": _("Sahur"),
    "iftar": _("İftar"),
    "clock": _("Belirli bir saat"),
}
#: (nominative, ablative) of each mark inside a sentence.
_MARK_FORMS = {
    "sabah_ezani": (_("sabah ezanı"), _("sabah ezanından")),
    "first_light": (_("şafak"), _("şafaktan")),
    "sunrise": (_("gün doğumu"), _("gün doğumundan")),
    "ogle_ezani": (_("öğle ezanı"), _("öğle ezanından")),
    "ikindi_ezani": (_("ikindi ezanı"), _("ikindi ezanından")),
    "sunset": (_("gün batımı"), _("gün batımından")),
    "aksam_ezani": (_("akşam ezanı"), _("akşam ezanından")),
    "dark": (_("hava kararması"), _("hava kararmasından")),
    "yatsi_ezani": (_("yatsı ezanı"), _("yatsı ezanından")),
    "sahur": (_("sahur"), _("sahurdan")),
    "iftar": (_("iftar"), _("iftardan")),
}
DAY_PARTS = {
    "sabaha_karsi": _("Sabaha karşı"),
    "sabah": _("Sabah"),
    "ogle": _("Öğlen"),
    "ikindi": _("İkindi vakti"),
    "aksam": _("Akşam"),
    "gece": _("Gece"),
    "gece_yarisi": _("Gece yarısı civarı"),
}
_DAY_PART_PHRASES = {
    "sabaha_karsi": _("sabaha karşı"),
    "sabah": _("sabah"),
    "ogle": _("öğlen"),
    "ikindi": _("ikindi vakti"),
    "aksam": _("akşam"),
    "gece": _("gece"),
    "gece_yarisi": _("gece yarısı civarında"),
}
TELLERS = {
    "mother": _("Annem anlattı"),
    "witness": _("Doğumda bulunan biri anlattı (babam, ninem, ebe…)"),
    "family": _("Aileden duyduğum bir hikâye"),
    "unsure": _("Emin değilim, belli belirsiz"),
}
_TELLER_NOTES = {
    "mother": _("annem anlattı"),
    "witness": _("doğumda bulunan biri anlattı"),
    "family": _("aileden duyduğum"),
    "unsure": _("emin değilim"),
}
CHANNELS = {
    "unknown": _("Bilmiyorum"),
    "present": _("Kapıda bekleyen hemen öğrendi"),
    "phone": _("Telefonla haber verildi"),
    "messenger": _("Biri gelip haber verdi"),
}

# Ablative suffix after a number, by the last word spoken (14:30 → "otuz" → 'dan).
_UNITS = {1: "den", 2: "den", 3: "ten", 4: "ten", 5: "ten", 6: "dan", 7: "den", 8: "den", 9: "dan"}
_TENS = {0: "dan", 10: "dan", 20: "den", 30: "dan", 40: "tan", 50: "den"}


def _number_ablative(n: int) -> str:
    return _TENS[n] if n % 10 == 0 else _UNITS[n % 10]


def clock_text(value: time) -> str:
    return value.strftime("%H:%M")


def clock_ablative(value: time) -> str:
    last = value.minute if value.minute else value.hour
    return f"{clock_text(value)}’{_number_ablative(last)}"


def _parse(value) -> time | None:
    if value in (None, ""):
        return None
    return value if isinstance(value, time) else time.fromisoformat(value)


def _mark(anchor: dict, which: str = "mark") -> tuple[str, str]:
    mark = anchor[which]
    if mark == "clock":
        at = _parse(anchor["clock" if which == "mark" else "until_clock"])
        return f"saat {clock_text(at)}", f"saat {clock_ablative(at)}"
    nominative, ablative = _MARK_FORMS[mark]
    return str(nominative), str(ablative)


def capitalize(text: str) -> str:
    if not text:
        return text
    first = "İ" if text[0] == "i" else text[0].upper()
    return first + text[1:]


def anchor_when(anchor: dict) -> str:
    relation = anchor["relation"]
    if relation == "during":
        return str(_DAY_PART_PHRASES[anchor["day_part"]])
    nominative, ablative = _mark(anchor)
    if relation == "after":
        return f"{ablative} sonra"
    if relation == "before":
        return f"{ablative} önce"
    if relation == "around":
        return f"{nominative} civarında"
    return f"{nominative} ile {_mark(anchor, 'until')[0]} arasında"


def anchor_sentence(anchor: dict) -> str:
    """'Doğum haberi ikindi ezanından sonra gelmiş' from a stored anchor."""
    when = anchor_when(anchor)
    moment = anchor.get("moment", "birth")
    if moment == "news":
        text = f"doğum haberi {when} gelmiş"
    elif moment == "labor":
        text = f"sancılar {when} başlamış"
    else:
        text = f"{when} doğmuşum"
    return capitalize(text)


def anchor_note(anchor: dict) -> str:
    note = str(_TELLER_NOTES[anchor.get("teller", "family")])
    if anchor.get("moment") == "news" and anchor.get("channel", "unknown") != "unknown":
        note += f" · {str(CHANNELS[anchor['channel']]).lower()}"
    return note


def _rising(description: str) -> dict:
    return {
        "text": _("Şu tarif sana ne kadar uyuyor?"),
        "quote": description,
        "options": {"yes": _("Çok uyuyor"), "some": _("Kısmen"), "no": _("Hiç uymuyor")},
    }


SKIP_LABEL = _("Bilmiyorum, emin değilim")

QUESTIONS: dict[str, dict] = {
    "first_impression": {
        "title": _("İlk izlenim"),
        "text": _("Seni yeni tanıyan biri ilk izlenimini nasıl anlatır?"),
        "options": {
            "fire": _("Enerjik, cesur, doğrudan"),
            "earth": _("Sakin, ağırbaşlı, güven veren"),
            "air": _("Konuşkan, meraklı, sosyal"),
            "water": _("Duygusal, sezgili, biraz çekingen"),
        },
    },
    "approach": {
        "title": _("Yeni bir ortam"),
        "text": _("Yeni bir ortama ya da yeni bir işe girdiğinde genelde ne yaparsın?"),
        "options": {
            "cardinal": _("Hemen bir şey başlatır, inisiyatif alırım"),
            "fixed": _("Kendi tavrımı korurum, kolay kolay değişmem"),
            "mutable": _("Ortamı okur, akışa göre şekil alırım"),
        },
    },
    "gaze": {
        "title": _("Bakışın"),
        "text": _("Bakışın için insanlar en çok ne der?"),
        "options": {
            "intense": _("Delici, yoğun, insanı tartan"),
            "soft": _("Yumuşak, dalgın, şefkatli"),
            "lively": _("Canlı, meraklı, hareketli"),
            "warm": _("Sıcak, kendinden emin, parlak"),
        },
    },
    "build": {
        "title": _("Genel görünüş"),
        "text": _("Bedenini ve duruşunu en iyi hangisi anlatır?"),
        "options": {
            "slender": _("İnce, uzun hatlı, hareketli"),
            "sturdy": _("Sağlam, güçlü, yere basan"),
            "angular": _("Kemikli, belirgin hatlı, dik duruşlu"),
            "soft": _("Yumuşak hatlı, orantılı, zarif"),
        },
    },
    "conflict": {
        "title": _("Anlaşmazlıklarda"),
        "text": _("Bir anlaşmazlık çıktığında genelde ne yaparsın?"),
        "options": {
            "direct": _("Düşündüğümü hemen ve açıkça söylerim"),
            "mediate": _("Ortayı bulmaya, gerginliği yumuşatmaya çalışırım"),
            "withdraw": _("Susarım ama kolay kolay unutmam"),
            "reason": _("Mantıkla ve mesafeli tartışırım"),
        },
    },
    "childhood": {
        "title": _("Çocukluğun"),
        "text": _("Çocukken büyükler senin için en çok ne derdi?"),
        "options": {
            "restless": _("Yerinde duramaz, her şeyi merak eder"),
            "calm": _("Uslu, sakin, düzenli"),
            "mature": _("Yaşından büyük, ciddi"),
            "dreamy": _("Hayalperest, kendi dünyasında"),
            "centre": _("Gösterişi sever, ilgi odağı olmak ister"),
        },
    },
    "outward": {
        "title": _("Dışa ya da içe dönüklük"),
        "text": _("Seni en çok ne besler?"),
        "options": {
            "outward": _("Dışarıda olmak, görünmek, insanların arasında olmak"),
            "inward": _("Evim, kendi alanım, iç dünyam"),
        },
    },
    "own_way": {
        "title": _("Kararların"),
        "text": _("Hayatındaki önemli kararlar genelde nasıl şekillenir?"),
        "options": {
            "self": _("Yönümü kendim çizerim, kendi başıma karar veririm"),
            "others": _("Yakınlarımla birlikte, onların ihtiyaçlarına göre"),
        },
    },
    "life_focus": {
        "title": _("Hayatının merkezi"),
        "text": _("Hayatının merkezinde en çok hangisi var?"),
        "options": {
            "career": _("İşim, adım, toplumdaki yerim"),
            "relationships": _("İlişkilerim, ortaklıklarım, birlikte olduğum insanlar"),
            "home": _("Evim, ailem, köklerim"),
            "self": _("Kendim: kendi yolumu bulmak, kendimi ifade etmek"),
        },
    },
    "solitude": {
        "title": _("Yalnız kalmak"),
        "text": _("Geri çekilmek, yalnız kalmak, perde arkasında çalışmak sana iyi gelir mi?"),
        "options": {
            "yes": _("Evet, buna düzenli olarak ihtiyaç duyarım"),
            "no": _("Pek değil, insanların arasında daha iyiyim"),
        },
    },
    "rising_saturn": {
        "title": _("Ciddiyet"),
        **_rising(
            _(
                "Çocukluğumdan beri ciddi ve sorumluluk sahibiyim, yaşımdan büyük görünürüm; "
                "ilk tanışmada mesafeli dururum."
            )
        ),
    },
    "rising_mars": {
        "title": _("Hareket"),
        **_rising(_("Hareketli, sportif ve sabırsızım; yüzümde ya da başımda küçük bir iz var.")),
    },
    "rising_jupiter": {
        "title": _("İyimserlik"),
        **_rising(_("İyimser, cömert ve güler yüzlüyüm; insanlar bana kolayca güvenir.")),
    },
    "rising_venus": {
        "title": _("Zarafet"),
        **_rising(_("Hoş, uyumlu ve zarif bulunurum; güzel şeylere, düzene ve barışa düşkünüm.")),
    },
    "rising_moon": {
        "title": _("Duygular yüzde"),
        **_rising(_("Yüzüm yuvarlak, ruh hâlim değişkendir; insanlar ne hissettiğimi yüzümden okur.")),
    },
    "rising_uranus": {
        "title": _("Aykırılık"),
        **_rising(_("Sıra dışı ve aykırı bulunurum; ani kararlar alırım, kalıplara sığmam.")),
    },
    "feelings": {
        "title": _("Duyguların"),
        "text": _("Duygularını genelde nasıl yaşarsın?"),
        "options": {
            "fire": _("Ani ve yoğun: parlar, çabuk sönerim"),
            "earth": _("Sakin ve kontrollü: kolay kolay sarsılmam"),
            "air": _("Konuşarak, düşünerek: biraz mesafeli"),
            "water": _("Derin ve uzun soluklu: içimde taşırım"),
        },
    },
}

STOP_REASONS = {
    "confident": _("Bir yükselen belirgin biçimde öne çıktı."),
    "enough": _("Soru sınırına ulaştık."),
    "exhausted": _("Kalan sorular sonucu artık pek değiştirmiyor."),
    "early": _("Sonucu erken görmek istedin; dilersen sorulara devam edebilirsin."),
}


def answer_sentence(question_key: str, option_key: str) -> str:
    q = QUESTIONS[question_key]
    return f"“{q['title']}” sorusuna verdiğin “{q['options'][option_key]}” cevabı"


# --- family ---------------------------------------------------------------------------

#: Kinship as the person picks it ("who is this?").
KIN = {
    "mother": _("Annem"),
    "father": _("Babam"),
    "sibling": _("Kardeşim"),
    "spouse": _("Eşim"),
    "child": _("Çocuğum"),
}
#: Kinship as the page names it back ("your mother").
KIN_YOURS = {
    "mother": _("Annen"),
    "father": _("Baban"),
    "sibling": _("Kardeşin"),
    "spouse": _("Eşin"),
    "child": _("Çocuğun"),
}
_KIN_GENITIVE = {
    "mother": "annenin",
    "father": "babanın",
    "sibling": "kardeşinin",
    "spouse": "eşinin",
    "child": "çocuğunun",
}
POINTS = {
    "sun": _("Güneş"),
    "moon": _("Ay"),
    "saturn": _("Satürn"),
    "venus": _("Venüs"),
    "asc": _("Yükselen"),
    "mc": _("MC"),
}
_POINT_POSSESSIVE = {
    "sun": "Güneşi",
    "moon": "Ayı",
    "saturn": "Satürnü",
    "venus": "Venüsü",
    "asc": "yükseleni",
    "mc": "MC’si",
}
_TARGET_DATIVE = {
    "asc": "yükselenine",
    "dsc": "alçalanına (DSC)",
    "mc": "tepe noktana (MC)",
    "ic": "dip noktana (IC)",
    "c3": "3. evinin başlangıcına",
    "c9": "9. evinin başlangıcına",
    "c5": "5. evinin başlangıcına",
    "c11": "11. evinin başlangıcına",
}


def point_text(point: dict, sign_labels: dict) -> str:
    """'Güneş Balık 21°', or 'Ay Akrep 10° (±7°)' when only the day is known."""
    lon = float(point["lon"]) % 360.0
    sign = sign_labels[SIGN_KEYS[int(lon // 30)]]
    text = f"{POINTS[point['name']]} {sign} {int(lon % 30)}°"
    spread = float(point.get("spread", 0.0))
    return f"{text} (±{round(spread)}°)" if spread >= 1.0 else text


def relative_note(relative: dict) -> str:
    if relative.get("time_known"):
        return str(_("doğum saati hesaba katıldı"))
    return str(_("yalnızca tarih: Ay’ın yeri yaklaşık"))


def echo_sentence(relative: dict, hit: dict, sign_label: str) -> str:
    """'Akrep yükselende annenin Güneşi tepe noktana (MC) denk geliyor'."""
    who = _KIN_GENITIVE[relative["kin"]]
    return f"{sign_label} yükselende {who} {_POINT_POSSESSIVE[hit['point']]} {_TARGET_DATIVE[hit['target']]} denk geliyor"


def relative_source(relative: dict) -> str:
    """'Annen için verdiğin doğum tarihi' (when no single hit explains the effect)."""
    return f"{KIN_YOURS[relative['kin']]} için verdiğin doğum tarihi"


# --- life events ----------------------------------------------------------------------

#: Event kinds as the person picks them, grouped (their own life, then the family's).
EVENT_GROUPS = (
    (
        _("Senin hayatından"),
        {
            "marriage": _("Evlilik ya da birlikte yaşamaya başlama"),
            "separation": _("Ayrılık ya da boşanma"),
            "child_birth": _("Çocuğumun doğumu"),
            "move": _("Taşınma (şehir ya da ülke değiştirme)"),
            "graduation": _("Mezuniyet"),
            "career_start": _("İlk iş ya da yeni bir işe başlama"),
            "promotion": _("Terfi ya da önemli bir başarı"),
            "job_loss": _("İşten ayrılma ya da çıkarılma"),
            "sudden": _("Ani, beklenmedik bir olay (kaza gibi; ayrıntı sorulmaz)"),
            "loss": _("Bir yakının kaybı"),
        },
    ),
    (
        _("Aileden"),
        {
            "sibling_birth": _("Kardeşimin doğumu"),
            "parents_separation": _("Annemle babamın ayrılması"),
            "parent_loss": _("Annemin ya da babamın kaybı"),
            "grandparent_loss": _("Büyükannemin ya da büyükbabamın kaybı"),
        },
    ),
)
#: Short names for lists and explanations.
EVENT_TITLES = {
    "marriage": _("Evlilik"),
    "separation": _("Ayrılık"),
    "child_birth": _("Çocuğunun doğumu"),
    "move": _("Taşınma"),
    "graduation": _("Mezuniyet"),
    "career_start": _("Yeni iş"),
    "promotion": _("Terfi ya da başarı"),
    "job_loss": _("İşten ayrılma"),
    "sudden": _("Ani olay"),
    "loss": _("Yakın kaybı"),
    "sibling_birth": _("Kardeşinin doğumu"),
    "parents_separation": _("Anne ve babanın ayrılığı"),
    "parent_loss": _("Ebeveyn kaybı"),
    "grandparent_loss": _("Büyükanne ya da büyükbaba kaybı"),
}
MONTHS = (
    _("Ocak"),
    _("Şubat"),
    _("Mart"),
    _("Nisan"),
    _("Mayıs"),
    _("Haziran"),
    _("Temmuz"),
    _("Ağustos"),
    _("Eylül"),
    _("Ekim"),
    _("Kasım"),
    _("Aralık"),
)
PLANETS = {
    "sun": "Güneş",
    "moon": "Ay",
    "venus": "Venüs",
    "mars": "Mars",
    "jupiter": "Jüpiter",
    "saturn": "Satürn",
    "uranus": "Uranüs",
    "neptune": "Neptün",
    "pluto": "Plüton",
}
#: "your Saturn" as a subject; "with Saturn" (comitative).
_PLANET_YOURS = {
    "sun": "Güneş’in",
    "moon": "Ay’ın",
    "venus": "Venüs’ün",
    "mars": "Mars’ın",
    "saturn": "Satürn’ün",
}
_PLANET_WITH = {
    "sun": "Güneş’le",
    "moon": "Ay’la",
    "venus": "Venüs’le",
    "mars": "Mars’la",
    "saturn": "Satürn’le",
}
#: "your Ascendant" / "your Midheaven" as a subject.
_ANGLE_YOURS = {"asc": "yükselenin", "mc": "tepe noktan (MC)"}
_AXIS_DATIVE = {"asc": "yükselen–alçalan eksenine", "mc": "MC–IC eksenine"}


def event_date_text(event: dict) -> str:
    """'12 Mart 2014', 'Mart 2014' or '2014'."""
    year, month, day = event["year"], event.get("month"), event.get("day")
    if month and day:
        return f"{day} {MONTHS[month - 1]} {year}"
    if month:
        return f"{MONTHS[month - 1]} {year}"
    return str(year)


def event_title(event: dict) -> str:
    """'Taşınma · Mart 2014'."""
    return f"{EVENT_TITLES[event['kind']]} · {event_date_text(event)}"


def technique_phrase(hit: dict) -> str:
    """What reached the angle: 'transit Satürn dip noktana (IC) denk geliyor' and the like."""
    technique, body, target = hit["technique"], hit["body"], hit["target"]
    if technique == "transit":
        return f"transit {PLANETS[body]} {_TARGET_DATIVE[target]} denk geliyor"
    if technique == "arc_angle":
        return f"solar arc ile ilerleyen {_ANGLE_YOURS[target]} doğum haritandaki {_PLANET_WITH[body]} aynı eksene geliyor"
    if technique == "arc_planet":
        return f"solar arc ile ilerleyen {_PLANET_YOURS[body]} {_AXIS_DATIVE[target]} ulaşıyor"
    return f"ilerletilmiş Ay {_TARGET_DATIVE[target]} denk geliyor"


def event_sentence(event: dict, hit: dict, sign_label: str) -> str:
    """'Taşınma (Mart 2014): Akrep yükselende transit Satürn dip noktana (IC) denk geliyor'."""
    when = f"{EVENT_TITLES[event['kind']]} ({event_date_text(event)})"
    return f"{when}: {sign_label} yükselende {technique_phrase(hit)}"


def event_source(event: dict) -> str:
    """'Taşınma (Mart 2014) tarihi' (when no single hit explains the effect)."""
    return f"{EVENT_TITLES[event['kind']]} ({event_date_text(event)}) tarihi"

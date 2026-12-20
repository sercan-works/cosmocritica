"""The transit calendar: a month of days, each with its tone, and the chosen day read in plain words.

The natal chart's "Takvim" tab (``?takvim=``). The month grid shows every day's tone
(flowing, mixed, tense or quiet, from ``engine.daily.day_scores``), the Moon's sign,
the moon phases and the transits that are exact that day. The chosen day reads the Moon
(its sign and the house it passes), the sky events, every fast transit active that day,
strongest first, and the house the Sun is lighting up. Times and day boundaries are the
site's time zone. A missing transit text falls back to the aspect type's own text, so
the page reads sensibly while texts are still being written.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from cosmocritica.charts.models import ChartMember, TimeAccuracy

from . import kb_keys as K
from . import labels as L
from .engine import daily as D
from .models import PersonNatal
from .presenters import TONE_CLASS
from .reading import Text, birth_line, load_texts
from .services import TRANSIT_RANGE

#: Transits a calendar cell names; the rest show as "+n".
MAX_CELL_PEAKS = 2
#: Strongest exact transits listed under the month.
MONTH_HIGHLIGHTS = 6
#: Transits shown up front on a day: within this share of their orb, and never fewer than ``MIN_SHOWN``.
STRONG_SHARE = 0.5
MIN_SHOWN = 3
#: Strength in plain words, by how far into its orb a transit is that day.
STRENGTHS = ((1 / 3, gettext_lazy("Çok güçlü")), (2 / 3, gettext_lazy("Güçlü")))
#: A transit's harmony share → how it colours the day (as in the synastry messages).
EFFECTS = ((0.7, "harmony"), (0.31, "mixed"))
EFFECT_LABELS = {
    "harmony": gettext_lazy("Destekleyici"),
    "mixed": gettext_lazy("Hem açar hem zorlar"),
    "tension": gettext_lazy("Zorlayıcı"),
}
#: What each day tone means, for the legend.
TONE_NOTES = {
    "flow": gettext_lazy("uyumlu etkiler ağır basıyor"),
    "mixed": gettext_lazy("kolaylıklar ve zorluklar bir arada"),
    "tense": gettext_lazy("gergin etkiler ağır basıyor"),
    "quiet": gettext_lazy("belirgin bir etki yok"),
}
#: Calendar flag in the chart URL.
FLAG = "takvim"


def grid_span(month: date) -> tuple[date, int]:
    """First day (a Monday) and length of the weeks that hold ``month``."""
    first = month - timedelta(days=month.weekday())
    next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    last = next_month - timedelta(days=1)
    end = last + timedelta(days=6 - last.weekday())
    return first, (end - first).days + 1


def _shift_month(month: date, step: int) -> date:
    index = month.year * 12 + month.month - 1 + step
    return date(index // 12, index % 12 + 1, 1)


def _url(day: date, *, month_only: bool = False) -> str:
    return f"?{FLAG}={day:%Y-%m}" if month_only else f"?{FLAG}={day.isoformat()}"


def _in_range(day: date) -> bool:
    return TRANSIT_RANGE[0] <= day <= TRANSIT_RANGE[1]


def _local(iso: str) -> datetime:
    return timezone.localtime(datetime.fromisoformat(iso))


def _hm(moment: datetime) -> str:
    return f"{moment:%H:%M}"


def _day_label(day: date) -> str:
    return date_format(day, "j F")


def _point(key: str) -> dict:
    term = L.BODIES.get(key) or L.ANGLES[key]
    return {"key": key, "symbol": term.symbol, "label": L.name_of(key)}


def strength(share_of_orb: float) -> str:
    for limit, label in STRENGTHS:
        if share_of_orb < limit:
            return str(label)
    return _("Hafif")


def effect(transit: dict) -> str:
    share = D.ease(transit)
    for limit, key in EFFECTS:
        if share >= limit:
            return key
    return "tension"


class Calendar:
    """One computed run of days (``services.calendar_sky``) seen through local dates."""

    def __init__(self, sky: dict):
        self.sky = sky
        self.first: date = sky["first"]
        self.n_days: int = sky["n_days"]
        self.by_day: dict[int, list[tuple[dict, float]]] = defaultdict(list)
        self.exact_days: dict[int, list[tuple[dict, datetime]]] = defaultdict(list)
        for transit in sky["transits"]:
            for d, orb_today in transit["days"]:
                self.by_day[d].append((transit, orb_today))
            for iso in transit["exact"]:
                moment = _local(iso)
                d = (moment.date() - self.first).days
                if 0 <= d < self.n_days:
                    self.exact_days[d].append((transit, moment))
        self.events: dict[int, list[dict]] = defaultdict(list)
        for event in sky["events"]:
            self.events[event["day"]].append(event)

    def date_of(self, d: int) -> date:
        return self.first + timedelta(days=d)

    def index_of(self, day: date) -> int:
        return (day - self.first).days

    def active(self, d: int) -> list[tuple[dict, float, float]]:
        """``(transit, orb that day, weight)`` of the transits active on day ``d``, strongest first."""
        rows = [(t, orb, D.weight(t, orb)) for t, orb in self.by_day.get(d, [])]
        return sorted(rows, key=lambda row: -row[2])

    def peaks(self, d: int) -> list[tuple[dict, datetime]]:
        """Transits exact on day ``d``, strongest first."""
        return sorted(self.exact_days.get(d, []), key=lambda row: -D.weight(row[0], 0.0))


# --- texts ---------------------------------------------------------------------------


def needed_keys(cal: Calendar, d: int, highlights: list[tuple[dict, datetime]]) -> set[str]:
    info, score = cal.sky["days"][d], cal.sky["scores"][d]
    keys = {K.day_key(score["band"]), K.tr_sign_key("moon", info["moon"]["sign"])}
    for body in K.TRANSIT_HOUSE_BODIES:
        if house := info[body]["house"]:
            keys |= {K.tr_house_key(body, house), K.house_key(house)}
    for event in cal.events.get(d, []):
        if event["kind"] == "phase":
            keys.add(K.phase_key(event["phase"]))
            if event.get("house"):
                keys.add(K.house_key(event["house"]))
        elif event["kind"] == "station":
            keys.add(K.station_key(event["direction"], event["body"]))
    for transit, _orb, _w in cal.active(d):
        keys |= {
            K.tr_pair_key(transit["body"], transit["target"], transit["tone"]),
            K.aspect_key(transit["aspect"]),
        }
    for transit, _moment in highlights:
        keys.add(K.tr_pair_key(transit["body"], transit["target"], transit["tone"]))
    return keys


def _keynote(texts: dict[str, Text], key: str) -> str:
    found = texts.get(key)
    return found.keynote if found else ""


# --- the month -----------------------------------------------------------------------


def _peak_cell(transit: dict) -> dict:
    kind = transit["aspect"]
    return {
        "a": L.BODIES[transit["body"]].symbol,
        "b": _point(transit["target"])["symbol"],
        "symbol": L.ASPECTS[kind].symbol,
        "tone": TONE_CLASS.get(kind, ""),
        "label": _("%(a)s ve %(b)s · %(aspect)s")
        % {
            "a": L.name_of(transit["body"]),
            "b": L.label(L.YOUR, transit["target"]),
            "aspect": L.label(L.ASPECTS, kind).lower(),
        },
    }


def _sky_mark(event: dict) -> dict | None:
    """A slow-moving sky event as a small mark on its day: a station or a planet changing sign."""
    body = event["body"]
    if body == "moon" or event["kind"] not in ("station", "ingress"):
        return None
    return {"symbol": L.BODIES[body].symbol, "label": event_label(event), "kind": event["kind"]}


def event_label(event: dict) -> str:
    body = L.name_of(event["body"])
    if event["kind"] == "phase":
        return _("%(phase)s · %(sign)s") % {
            "phase": L.label(L.PHASES, event["phase"]),
            "sign": L.label(L.SIGNS, event["sign"]),
        }
    if event["kind"] == "station":
        return f"{body} {L.label(L.STATIONS, event['direction'])}"
    if event["kind"] == "ingress":
        if event["retrograde"]:
            return _("%(body)s geri giderek %(sign)s burcuna dönüyor") % {
                "body": body,
                "sign": L.label(L.SIGNS, event["sign"]),
            }
        return _("%(body)s %(sign)s burcuna geçiyor") % {
            "body": body,
            "sign": L.label(L.SIGNS, event["sign"]),
        }
    if event["kind"] == "house":
        return _("%(body)s %(n)s. evinize geçiyor") % {"body": body, "n": event["house"]}
    raise ValueError(event["kind"])  # pragma: no cover - the engine makes these four


def cells(cal: Calendar, month: date, selected: date) -> list[list[dict]]:
    """The month's weeks, Monday first; days of the neighbouring months are shown dimmed."""
    today = timezone.localdate()
    rows = []
    for d in range(cal.n_days):
        day = cal.date_of(d)
        band = cal.sky["scores"][d]["band"]
        moon = cal.sky["days"][d]["moon"]
        peaks = cal.peaks(d)
        phase = next((e for e in cal.events.get(d, []) if e["kind"] == "phase"), None)
        marks = [m for e in cal.events.get(d, []) if (m := _sky_mark(e))]
        aria = [date_format(day, "j F l"), str(L.DAY_TONES[band])]
        aria.append(_("Ay %(sign)s burcunda") % {"sign": L.label(L.SIGNS, moon["sign"])})
        if phase:
            aria.append(L.label(L.PHASES, phase["phase"]))
        if peaks:
            aria.append(_("%(n)s tam açı") % {"n": len(peaks)})
        rows.append(
            {
                "date": day,
                "number": day.day,
                "in_month": day.month == month.month,
                "is_today": day == today,
                "is_selected": day == selected,
                "band": band,
                "moon_symbol": L.SIGNS[moon["sign"]].symbol,
                "moon_sign": L.label(L.SIGNS, moon["sign"]),
                "phase": phase["phase"] if phase else "",
                "phase_label": L.label(L.PHASES, phase["phase"]) if phase else "",
                "peaks": [_peak_cell(t) for t, _m in peaks[:MAX_CELL_PEAKS]],
                "more": max(len(peaks) - MAX_CELL_PEAKS, 0),
                "marks": marks,
                "url": _url(day) if _in_range(day) else "",
                "aria": " · ".join(aria),
            }
        )
    return [rows[i : i + 7] for i in range(0, len(rows), 7)]


def month_highlights(cal: Calendar, month: date) -> list[tuple[dict, datetime]]:
    """The month's strongest exact transits (the Moon's come and go within hours: left out)."""
    found = []
    for d in range(cal.n_days):
        if cal.date_of(d).month != month.month:
            continue
        found += [(t, m) for t, m in cal.exact_days.get(d, []) if t["body"] != "moon"]
    found.sort(key=lambda row: (-D.weight(row[0], 0.0), row[1]))
    return sorted(found[:MONTH_HIGHLIGHTS], key=lambda row: row[1])


def highlight_rows(rows: list[tuple[dict, datetime]], texts: dict[str, Text]) -> list[dict]:
    out = []
    for transit, moment in rows:
        cell = _peak_cell(transit)
        out.append(
            {
                **cell,
                "date": moment.date(),
                "day_label": _day_label(moment.date()),
                "url": _url(moment.date()),
                "keynote": _keynote(
                    texts, K.tr_pair_key(transit["body"], transit["target"], transit["tone"])
                ),
            }
        )
    return out


def month_sky(cal: Calendar, month: date) -> list[dict]:
    """The month's phases, stations and sign changes of the planets (the Moon's ingresses are daily)."""
    out = []
    for d in range(cal.n_days):
        day = cal.date_of(d)
        if day.month != month.month:
            continue
        for event in cal.events.get(d, []):
            if event["kind"] == "house" or (event["kind"] == "ingress" and event["body"] == "moon"):
                continue
            moment = _local(event["at"])
            out.append(
                {
                    "kind": event["kind"],
                    "phase": event.get("phase", ""),
                    "symbol": L.BODIES[event["body"]].symbol if event["kind"] != "phase" else "",
                    "label": event_label(event),
                    "day_label": _day_label(day),
                    "time": _hm(moment),
                    "url": _url(day),
                }
            )
    return out


# --- the chosen day ------------------------------------------------------------------


def _timing(transit: dict, day: date) -> tuple[str, str]:
    """``(status, when)``: exact today, building up to an exact pass or easing off one."""
    exacts = [_local(x) for x in transit["exact"]]
    today = [m for m in exacts if m.date() == day]
    if today:
        return "exact", _("Tam açı bugün, saat %(time)s") % {"time": _hm(today[0])}
    ahead = [m for m in exacts if m.date() > day]
    if ahead:
        return "applying", _("Güçleniyor · tam açı %(day)s") % {"day": _day_label(ahead[0].date())}
    behind = [m for m in exacts if m.date() < day]
    if behind:
        return "separating", _("Azalıyor · tam açı %(day)s idi") % {"day": _day_label(behind[-1].date())}
    return "near", _("Tam açıya ulaşmadan dönüyor")


def _span(transit: dict) -> str:
    start = _("uzun süredir") if transit["starts_before"] else _day_label(_local(transit["start"]).date())
    end = _("sürüyor") if transit["ends_after"] else _day_label(_local(transit["end"]).date())
    return f"{start} – {end}"


def transit_card(transit: dict, orb_today: float, day: date, texts: dict[str, Text], approx: bool) -> dict:
    kind, body, target = transit["aspect"], transit["body"], transit["target"]
    status, when = _timing(transit, day)
    how = effect(transit)
    return {
        "key": f"{body}-{target}-{kind}-{transit['start'][:10]}",
        "a": _point(body),
        "b": {**_point(target), "label": L.label(L.YOUR, target)},
        "aspect": L.label(L.ASPECTS, kind),
        "symbol": L.ASPECTS[kind].symbol,
        "tone": TONE_CLASS.get(kind, ""),
        "strength": strength(orb_today / transit["orb"]),
        "share": orb_today / transit["orb"],
        "effect": how,
        "effect_label": str(EFFECT_LABELS[how]),
        "status": status,
        "when": when,
        "span": _span(transit),
        "text": texts.get(K.tr_pair_key(body, target, transit["tone"])),
        "aspect_text": texts.get(K.aspect_key(kind)),
        "uncertain": approx and target in ("asc", "mc"),
    }


def split_cards(cards: list[dict]) -> tuple[list[dict], list[dict]]:
    strong = sum(card["share"] < STRONG_SHARE for card in cards)
    shown = max(strong, MIN_SHOWN)
    return cards[:shown], cards[shown:]


def _house_part(texts: dict[str, Text], body: str, house: int | None) -> dict | None:
    if not house:
        return None
    area = texts.get(K.house_key(house))
    return {
        "number": house,
        "area": area.keynote if area else "",
        "text": texts.get(K.tr_house_key(body, house)),
    }


def _changes(cal: Calendar, d: int, body: str) -> list[str]:
    """``"18:40 · Ay Oğlak burcuna geçiyor"`` for the body's sign and house changes that day."""
    return [
        f"{_hm(_local(e['at']))} · {event_label(e)}"
        for e in cal.events.get(d, [])
        if e["body"] == body and e["kind"] in ("ingress", "house")
    ]


def sky_cards(cal: Calendar, d: int, texts: dict[str, Text]) -> list[dict]:
    out = []
    for event in cal.events.get(d, []):
        if event["kind"] == "phase":
            text = texts.get(K.phase_key(event["phase"]))
        elif event["kind"] == "station":
            text = texts.get(K.station_key(event["direction"], event["body"]))
        elif event["kind"] == "ingress" and event["body"] != "moon":
            text = None
        else:
            continue
        house = event.get("house")
        out.append(
            {
                "kind": event["kind"],
                "phase": event.get("phase", ""),
                "symbol": L.BODIES[event["body"]].symbol if event["kind"] != "phase" else "",
                "label": event_label(event),
                "time": _hm(_local(event["at"])),
                "house": house,
                "house_area": _keynote(texts, K.house_key(house)) if house else "",
                "text": text,
            }
        )
    return out


def day_detail(cal: Calendar, day: date, texts: dict[str, Text], natal: PersonNatal, approx: bool) -> dict:
    d = cal.index_of(day)
    info, score = cal.sky["days"][d], cal.sky["scores"][d]
    total = score["harmony"] + score["tension"]
    harmony_pct = round(100 * score["harmony"] / total) if total else 50
    cards = [transit_card(t, orb, day, texts, approx) for t, orb, _w in cal.active(d)]
    main, more = split_cards(cards)
    moon, sun = info["moon"], info["sun"]
    previous, following = day - timedelta(days=1), day + timedelta(days=1)
    return {
        "date": day,
        "is_today": day == timezone.localdate(),
        "band": score["band"],
        "band_label": L.label(L.DAY_TONES, score["band"]),
        "band_text": texts.get(K.day_key(score["band"])),
        "harmony_pct": harmony_pct,
        "tension_pct": 100 - harmony_pct,
        "moon": {
            "sign": L.label(L.SIGNS, moon["sign"]),
            "symbol": L.SIGNS[moon["sign"]].symbol,
            "text": texts.get(K.tr_sign_key("moon", moon["sign"])),
            "house": _house_part(texts, "moon", moon["house"]),
            "changes": _changes(cal, d, "moon"),
        },
        "sun": {
            "sign": L.label(L.SIGNS, sun["sign"]),
            "symbol": L.SIGNS[sun["sign"]].symbol,
            "house": _house_part(texts, "sun", sun["house"]),
            "changes": _changes(cal, d, "sun"),
        },
        "sky": sky_cards(cal, d, texts),
        "cards": cards,
        "main": main,
        "more": more,
        "previous": {"url": _url(previous), "label": _day_label(previous)} if _in_range(previous) else None,
        "next": {"url": _url(following), "label": _day_label(following)} if _in_range(following) else None,
    }


def _month_link(month: date) -> dict | None:
    last = _shift_month(month, 1) - timedelta(days=1)
    if not (_in_range(month) or _in_range(last)):
        return None
    return {"url": _url(month, month_only=True), "label": date_format(month, "F Y")}


def calendar_context(member: ChartMember, natal: PersonNatal, month: date, selected: date, sky: dict) -> dict:
    cal = Calendar(sky)
    highlights = month_highlights(cal, month)
    texts = load_texts(needed_keys(cal, cal.index_of(selected), highlights))
    person = member.person
    approx = person.time_accuracy == TimeAccuracy.APPROX
    today = timezone.localdate()
    return {
        "person": person,
        "natal": natal,
        "birth_line": birth_line(person),
        "time_known": natal.time_known,
        "month": month,
        "month_label": date_format(month, "F Y"),
        "previous_month": _month_link(_shift_month(month, -1)),
        "next_month": _month_link(_shift_month(month, 1)),
        "today_url": "" if selected == today else _url(today),
        "weekdays": [date_format(cal.date_of(i), "D") for i in range(7)],
        "weeks": cells(cal, month, selected),
        "highlights": highlight_rows(highlights, texts),
        "month_sky": month_sky(cal, month),
        "day": day_detail(cal, selected, texts, natal, approx),
        "tones": [{"key": k, "label": L.label(L.DAY_TONES, k), "note": TONE_NOTES[k]} for k in D.DAY_BANDS],
        "in_review": any(t.in_review for t in texts.values()),
    }

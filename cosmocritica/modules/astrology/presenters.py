"""Turn stored charts into what the chart pages show: natal, transits and synastry."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from cosmocritica.astro.bodies import WESTERN_BODIES
from cosmocritica.charts.models import ChartMember
from cosmocritica.charts.presenters import Attr, birth_facts

from . import labels as L
from .engine.data.aspects import TONE
from .engine.data.signs import PLANETS
from .models import PersonNatal

BODY_ORDER = [str(b) for b in WESTERN_BODIES]
PLANET_KEYS = frozenset(str(p) for p in PLANETS)
#: Planets and angles: aspects between these lead; the nodes, Chiron and Lilith fold away.
CORE_KEYS = PLANET_KEYS | {"asc", "mc"}
#: Synastry's classic contacts: the lights, the love planets and the Ascendant.
PERSONAL_KEYS = frozenset({"sun", "moon", "venus", "mars", "asc"})
#: Synastry wheels draw only the tightest planet/angle contacts; the tables list them all.
WHEEL_SYNASTRY_LINES = 15
#: Table marks follow the wheel's line colours; conjunctions and minors stay neutral.
TONE_CLASS = {k: v for k, v in TONE.items() if v != "blend"}


@dataclass
class Uncertain:
    label: str
    options: list[dict] = field(default_factory=list)  # [{value, share_pct}]


# --- formatting -----------------------------------------------------------------------


def dms(degree: float) -> str:
    """10.548 → "10°32′" (minutes truncated, as ephemerides print them)."""
    minutes = int(degree * 60 + 1e-9)
    d, m = divmod(minutes, 60)
    return f"{d}°{m:02d}′"


def position(point: dict) -> str:
    return f"{dms(point['degree'])} {L.label(L.SIGNS, point['sign'])}"


def house_label(number: int) -> str:
    return _("%(n)s. ev") % {"n": number}


def _names(keys) -> str:
    return ", ".join(L.name_of(k) for k in keys)


def _pct(share: float) -> int:
    return round(share * 100)


# --- headline ------------------------------------------------------------------------


def dominant(groups: dict[str, list], vocabulary: dict) -> str:
    counts = {key: len(members) for key, members in groups.items()}
    top = max(counts.values(), default=0)
    if not top:
        return ""
    leaders = [L.label(vocabulary, key) for key, n in counts.items() if n == top]
    return " / ".join(leaders) + " · " + ngettext("%(n)s gezegen", "%(n)s gezegen", top) % {"n": top}


def ruler_value(ruler: dict | None) -> str:
    if not ruler:
        return ""
    modern, traditional = ruler["modern"], ruler["traditional"]
    if modern == traditional:
        return L.name_of(modern)
    return _("%(modern)s (modern) · %(traditional)s (geleneksel)") % {
        "modern": L.name_of(modern),
        "traditional": L.name_of(traditional),
    }


def headline(result: dict) -> list[Attr]:
    bodies, angles = result["bodies"], result["angles"]
    attrs = [
        Attr(
            _("Güneş burcu"),
            L.label(L.SIGNS, bodies["sun"]["sign"]),
            note=dms(bodies["sun"]["degree"]),
            key="sun",
        ),
        Attr(
            _("Ay burcu"),
            L.label(L.SIGNS, bodies["moon"]["sign"]),
            note=dms(bodies["moon"]["degree"]),
            key="moon",
        ),
    ]
    if angles:
        asc = angles["asc"]
        attrs.append(Attr(_("Yükselen"), L.label(L.SIGNS, asc["sign"]), note=dms(asc["degree"]), key="asc"))
        attrs.append(Attr(_("Harita yöneticisi"), ruler_value(result["chart_ruler"]), key="ruler"))
    balance = result["balance"]
    attrs.append(Attr(_("Baskın element"), dominant(balance["elements"], L.ELEMENTS), key="element"))
    attrs.append(Attr(_("Baskın nitelik"), dominant(balance["modalities"], L.MODALITIES), key="modality"))
    return attrs


# --- tables --------------------------------------------------------------------------


def planet_rows(result: dict) -> list[dict]:
    rows = []
    for key in BODY_ORDER:
        body = result["bodies"].get(key)
        if body is None:
            continue
        rows.append(
            {
                "key": key,
                "symbol": L.BODIES[key].symbol,
                "label": L.name_of(key),
                "sign": L.label(L.SIGNS, body["sign"]),
                "sign_symbol": L.SIGNS[body["sign"]].symbol,
                "degree": dms(body["degree"]),
                "house": body["house"],
                "retrograde": body["retrograde"],
                "dignities": [L.label(L.DIGNITIES, d) for d in body["dignities"]],
            }
        )
    return rows


def angle_rows(result: dict) -> list[dict]:
    angles = result["angles"]
    if not angles:
        return []
    return [
        {
            "key": key,
            "abbr": term.symbol,
            "label": str(term),
            "sign": L.label(L.SIGNS, angles[key]["sign"]),
            "sign_symbol": L.SIGNS[angles[key]["sign"]].symbol,
            "degree": dms(angles[key]["degree"]),
        }
        for key, term in L.ANGLES.items()
    ]


def house_rows(result: dict) -> list[dict]:
    houses = result["houses"]
    if not houses:
        return []
    occupants: dict[int, list[str]] = {}
    for key in BODY_ORDER:
        body = result["bodies"].get(key)
        if body and body["house"]:
            occupants.setdefault(body["house"], []).append(key)
    rows = []
    for number, cusp in enumerate(houses["cusps"], start=1):
        rows.append(
            {
                "number": number,
                "sign": L.label(L.SIGNS, cusp["sign"]),
                "sign_symbol": L.SIGNS[cusp["sign"]].symbol,
                "degree": dms(cusp["degree"]),
                "bodies": [
                    {"symbol": L.BODIES[k].symbol, "label": L.name_of(k)} for k in occupants.get(number, [])
                ],
            }
        )
    return rows


def _point_cell(key: str) -> dict:
    term = L.BODIES.get(key) or L.ANGLES.get(key)
    symbol = term.symbol if term else ""
    return {"symbol": symbol, "label": L.name_of(key), "is_angle": key in L.ANGLES}


def between_planets(aspect: dict) -> bool:
    return aspect["a"] in PLANET_KEYS and aspect["b"] in PLANET_KEYS


def aspect_groups(aspects: list[dict]) -> dict[str, list[dict]]:
    """Major aspects between the ten planets first; those to points and the minors fold away."""
    majors = [a for a in aspects if a["major"]]
    return {
        "planets": aspect_rows([a for a in majors if between_planets(a)]),
        "points": aspect_rows([a for a in majors if not between_planets(a)]),
        "minor": aspect_rows([a for a in aspects if not a["major"]]),
    }


def aspect_rows(aspects: list[dict]) -> list[dict]:
    rows = []
    for a in aspects:
        rows.append(
            {
                "a": _point_cell(a["a"]),
                "b": _point_cell(a["b"]),
                "key": a["aspect"],
                "label": L.label(L.ASPECTS, a["aspect"]),
                "symbol": L.ASPECTS[a["aspect"]].symbol,
                "tone": TONE_CLASS.get(a["aspect"], ""),
                "orb": dms(a["orb"]),
                "motion": "" if "applying" not in a else _("yaklaşan") if a["applying"] else _("ayrılan"),
                "out_of_sign": a["out_of_sign"],
            }
        )
    return rows


def balance_rows(groups: dict[str, list], vocabulary: dict) -> list[dict]:
    total = sum(len(v) for v in groups.values()) or 1
    return [
        {
            "key": key,
            "label": L.label(vocabulary, key),
            "count": len(groups.get(key, [])),
            "percent": round(100 * len(groups.get(key, [])) / total),
            "bodies": [{"symbol": L.BODIES[b].symbol, "label": L.name_of(b)} for b in groups.get(key, [])],
        }
        for key in vocabulary
    ]


def stellium_rows(stelliums: list[dict]) -> list[str]:
    out = []
    for s in stelliums:
        where = (
            _("%(sign)s burcunda") % {"sign": L.label(L.SIGNS, s["key"])}
            if s["by"] == "sign"
            else _("%(house)s. evde") % {"house": s["key"]}
        )
        out.append(f"{where}: {_names(s['bodies'])}")
    return out


# --- uncertainty ---------------------------------------------------------------------


def _uncertain_title(key: str) -> str:
    if key == "asc_sign":
        return _("Yükselen")
    if key == "mc_sign":
        return _("Tepe noktası (MC)")
    kind, _sep, body = key.partition(":")
    if kind == "sign":
        return _("%(body)s burcu") % {"body": L.name_of(body)}
    return _("%(body)s evi") % {"body": L.name_of(body)}


def _uncertain_value(key: str, value) -> str:
    return house_label(value) if key.startswith("house:") else L.label(L.SIGNS, value)


def _uncertain_order(key: str) -> tuple[int, int]:
    if key in ("asc_sign", "mc_sign"):
        return (0, 0 if key == "asc_sign" else 1)
    kind, _sep, body = key.partition(":")
    index = BODY_ORDER.index(body) if body in BODY_ORDER else len(BODY_ORDER)
    return (1 if kind == "sign" else 2, index)


def uncertainty_rows(uncertainty: dict | None) -> tuple[list[Uncertain], list[Uncertain]]:
    """``(signs, houses)``: attributes that take more than one value across the birth window."""
    if not uncertainty:
        return [], []
    signs, houses = [], []
    for key in sorted(uncertainty["attributes"], key=_uncertain_order):
        options = uncertainty["attributes"][key]
        if len(options) < 2:
            continue
        row = Uncertain(
            _uncertain_title(key),
            [{"value": _uncertain_value(key, o["value"]), "share_pct": _pct(o["share"])} for o in options],
        )
        (houses if key.startswith("house:") else signs).append(row)
    return signs, houses


# --- settings and the wheel ----------------------------------------------------------


def settings_facts(natal: PersonNatal) -> list[Attr]:
    facts = [Attr(_("Zodyak"), _("Tropikal"))]
    if natal.time_known:
        used = natal.house_system_used or natal.house_system
        note = ""
        if used != natal.house_system:
            note = _("Kutup bölgesinde %(requested)s tanımsız olduğu için %(used)s kullanıldı.") % {
                "requested": L.label(L.HOUSE_SYSTEMS, natal.house_system),
                "used": L.label(L.HOUSE_SYSTEMS, used),
            }
        facts.append(Attr(_("Ev sistemi"), L.label(L.HOUSE_SYSTEMS, used), note=note))
    else:
        facts.append(Attr(_("Ev sistemi"), _("doğum saati olmadan evler ve yükselen hesaplanmaz")))
    node = _("gerçek düğüm") if natal.node_mode == "true" else _("ortalama düğüm")
    facts.append(Attr(_("Ay düğümleri"), node))
    facts.append(Attr(_("Lilith"), _("ortalama Kara Ay")))
    facts.append(Attr(_("Efemeris"), natal.provider))
    return facts


def body_titles(result: dict) -> dict[str, str]:
    titles = {}
    for key, body in result["bodies"].items():
        parts = [L.name_of(key), position(body)]
        if body["house"]:
            parts.append(house_label(body["house"]))
        if body["retrograde"]:
            parts.append(_("geri hareket"))
        titles[key] = " · ".join(parts)
    return titles


def aspect_counts(aspects: list[dict]) -> dict[str, int]:
    return dict(Counter("major" if a["major"] else "minor" for a in aspects))


def natal_context(member: ChartMember, natal: PersonNatal) -> dict:
    result = natal.result
    sign_rows, house_changes = uncertainty_rows(natal.uncertainty)
    balance = result["balance"]
    return {
        "person": member.person,
        "natal": natal,
        "result": result,
        "headline": headline(result),
        "birth_facts": birth_facts(member.person),
        "settings_facts": settings_facts(natal),
        "planets": planet_rows(result),
        "angles": angle_rows(result),
        "houses": house_rows(result),
        "aspects": aspect_groups(result["aspects"]),
        "elements": balance_rows(balance["elements"], L.ELEMENTS),
        "modalities": balance_rows(balance["modalities"], L.MODALITIES),
        "hemispheres": balance_rows(balance["hemispheres"], L.HEMISPHERES)
        if balance.get("hemispheres")
        else [],
        "stelliums": stellium_rows(result["stelliums"]),
        "uncertain_signs": sign_rows,
        "uncertain_houses": house_changes,
        "time_known": natal.time_known,
        "time_certain": natal.time_certain,
        "wheel_names": L.wheel_names(),
        "wheel_titles": body_titles(result),
    }


# --- transits --------------------------------------------------------------------------


def _local(iso: str) -> datetime:
    return timezone.localtime(datetime.fromisoformat(iso))


def transit_body_rows(transits: dict) -> list[dict]:
    rows = []
    for key in BODY_ORDER:
        body = transits["bodies"].get(key)
        if body is None:
            continue
        rows.append(
            {
                "key": key,
                "symbol": L.BODIES[key].symbol,
                "label": L.name_of(key),
                "sign": L.label(L.SIGNS, body["sign"]),
                "sign_symbol": L.SIGNS[body["sign"]].symbol,
                "degree": dms(body["degree"]),
                "retrograde": body["retrograde"],
                "house": body["house"],
            }
        )
    return rows


def transit_aspect_groups(aspects: list[dict]) -> dict[str, list[dict]]:
    """Transiting planets to natal planets and angles first; the rest folds away."""
    core = [a for a in aspects if a["a"] in PLANET_KEYS and a["b"] in CORE_KEYS]
    return {
        "core": aspect_rows(core),
        "other": aspect_rows([a for a in aspects if a not in core]),
    }


def timeline_rows(timeline: list[dict]) -> list[dict]:
    rows = []
    for e in timeline:
        rows.append(
            {
                "body": _point_cell(e["body"]),
                "target": _point_cell(e["target"]),
                "key": e["aspect"],
                "label": L.label(L.ASPECTS, e["aspect"]),
                "symbol": L.ASPECTS[e["aspect"]].symbol,
                "tone": TONE_CLASS.get(e["aspect"], ""),
                "start": _local(e["start"]),
                "end": _local(e["end"]),
                "starts_before": e["starts_before"],
                "ends_after": e["ends_after"],
                "exact": [_local(x) for x in e["exact"]],
                "closest": "" if e["exact"] else dms(e["min_orb"]),
                "miss": e.get("miss") or "",
            }
        )
    return rows


def transit_titles(transits: dict) -> dict[str, str]:
    titles = {}
    for key, body in transits["bodies"].items():
        parts = [_("Transit %(body)s") % {"body": L.name_of(key)}, position(body)]
        if body["house"]:
            parts.append(_("doğum haritanızın %(n)s. evinde") % {"n": body["house"]})
        if body["retrograde"]:
            parts.append(_("geri hareket"))
        titles[key] = " · ".join(parts)
    return titles


def transit_context(member: ChartMember, natal: PersonNatal, data: dict, day_value: str) -> dict:
    transits = data["transits"]
    return {
        "person": member.person,
        "natal": natal,
        "result": natal.result,
        "transits": transits,
        "transit_at": timezone.localtime(data["at"]),
        "transit_day": day_value,
        "is_now": day_value == "",
        "transit_bodies": transit_body_rows(transits),
        "transit_aspects": transit_aspect_groups(transits["aspects"]),
        "timeline": timeline_rows(data["timeline"]),
        "time_known": natal.time_known,
        "wheel_names": L.wheel_names(),
        "wheel_titles": body_titles(natal.result),
        "outer_titles": transit_titles(transits),
    }


# --- synastry --------------------------------------------------------------------------


def _synastry_rows(aspects: list[dict], names: tuple[str, str]) -> list[dict]:
    rows = aspect_rows(aspects)
    for row in rows:
        row["a"]["owner"], row["b"]["owner"] = names
    return rows


def synastry_groups(aspects: list[dict], names: tuple[str, str]) -> dict[str, list[dict]]:
    personal = [a for a in aspects if a["a"] in PERSONAL_KEYS and a["b"] in PERSONAL_KEYS]
    core = [a for a in aspects if a["a"] in CORE_KEYS and a["b"] in CORE_KEYS and a not in personal]
    other = [a for a in aspects if a not in personal and a not in core]
    return {
        "personal": _synastry_rows(personal, names),
        "core": _synastry_rows(core, names),
        "other": _synastry_rows(other, names),
    }


def overlay_rows(overlay: dict[str, int] | None) -> list[dict]:
    """``[{number, bodies: [...]}]`` for the twelve houses of the host, or [] without a birth time."""
    if overlay is None:
        return []
    by_house: dict[int, list[str]] = {}
    for key in [*BODY_ORDER, "asc", "mc"]:
        if key in overlay:
            by_house.setdefault(overlay[key], []).append(key)
    return [{"number": n, "bodies": [_point_cell(k) for k in by_house.get(n, [])]} for n in range(1, 13)]


def synastry_context(pairs: list[tuple[ChartMember, PersonNatal]], result: dict) -> dict:
    (ma, na), (mb, nb) = pairs
    names = (ma.person.name, mb.person.name)
    tones = result["tones"]
    return {
        "people": [
            {"member": m, "natal": n, "headline": headline(n.result)[:3], "ring": ring}
            for (m, n), ring in zip(pairs, ("inner", "outer"), strict=True)
        ],
        "names": names,
        "aspects": synastry_groups(result["aspects"], names),
        "wheel_aspects": sorted(
            (a for a in result["aspects"] if a["a"] in CORE_KEYS and a["b"] in CORE_KEYS),
            key=lambda a: a["orb"],
        )[:WHEEL_SYNASTRY_LINES],
        "wheel_lines": WHEEL_SYNASTRY_LINES,
        "tones": [
            {"key": k, "label": L.label(L.TONES, k), "count": tones.get(k, 0)}
            for k in ("soft", "hard", "blend")
        ],
        "overlay_a_in_b": overlay_rows(result["overlays"]["a_in_b"]),
        "overlay_b_in_a": overlay_rows(result["overlays"]["b_in_a"]),
        "result_a": na.result,
        "result_b": nb.result,
        "time_certain": na.time_certain and nb.time_certain,
        "wheel_names": L.wheel_names(),
        "wheel_titles": body_titles(na.result),
        "outer_titles": body_titles(nb.result),
    }

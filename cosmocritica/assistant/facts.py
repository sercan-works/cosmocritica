"""Chart results as compact, labelled facts for Claude.

Names use the site's Turkish vocabulary (so the answers match the chart pages); English
keys stay beside them where Claude needs them to ask for a text (``assistant.texts``).
Coordinates, birth places and exact instants are left out: Claude does not need them.
"""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone

from cosmocritica.core.ephemeris import get_provider
from cosmocritica.modules.astrology import kb_keys as AK
from cosmocritica.modules.astrology import labels as AL
from cosmocritica.modules.astrology import services as astro
from cosmocritica.modules.astrology.engine import compatibility
from cosmocritica.modules.astrology.presenters import dms
from cosmocritica.modules.astrology.reading import readable_pair
from cosmocritica.modules.humandesign import labels as HL
from cosmocritica.modules.humandesign import services as hd
from cosmocritica.modules.humandesign.engine import compute_composite, compute_transit

from . import texts
from .subjects import Subject

#: Minor aspects are listed only when this tight (degrees).
MINOR_ORB = 2.0
#: Synastry and transit aspects are listed when at least this tight, at most this many.
CONTACT_ORB = 6.0
MAX_CONTACTS = 40
TIME_NOTES = {
    "exact": "Doğum saati kesin.",
    "approx": "Doğum saati yaklaşık: saatle değişen özellikler 'uncertain' altında.",
    "unknown": (
        "Doğum saati bilinmiyor: yükselen, MC ve evler hesaplanmadı; gün içinde değişen özellikler "
        "'uncertain' altında."
    ),
}


def _compact(data: dict) -> dict:
    """Drop empty values so the JSON stays short."""
    return {k: v for k, v in data.items() if v not in (None, "", [], {}, False)}


def _local(iso: str) -> str:
    return timezone.localtime(datetime.fromisoformat(iso)).strftime("%Y-%m-%d %H:%M")


def person_header(subject: Subject) -> dict:
    person = subject.person
    return _compact(
        {
            "person": subject.label,
            "birth_date": person.birth_date.isoformat(),
            "birth_time": person.birth_time.strftime("%H:%M")
            if subject.time_known and person.birth_time
            else "",
            "time": TIME_NOTES[subject.time_accuracy],
        }
    )


# --- astrology -------------------------------------------------------------------------


def _sign(key: str) -> str:
    return AL.label(AL.SIGNS, key)


def _aspect_line(aspect: dict, names: tuple[str, str] = ("", "")) -> str:
    a = f"{names[0]} {AL.name_of(aspect['a'])}".strip()
    b = f"{names[1]} {AL.name_of(aspect['b'])}".strip()
    line = f"{a} {AL.label(AL.ASPECTS, aspect['aspect']).lower()} {b} (orb {dms(aspect['orb'])}"
    if "applying" in aspect:
        line += ", yaklaşan" if aspect["applying"] else ", ayrılan"
    return line + ")"


def _uncertain(uncertainty: dict | None) -> dict:
    """``{attribute: {value: share}}`` for what changes across the possible birth times."""
    return (uncertainty or {}).get("changing") or {}


def natal(subject: Subject) -> dict:
    natal = subject.natal()
    r = natal.result
    bodies, angles, houses = r["bodies"], r["angles"], r["houses"]
    keys = set()
    for key, body in bodies.items():
        if key in AK.IN_SIGN_KEYS:
            keys.add(AK.in_sign_key(key, body["sign"]))
        if key in AK.IN_HOUSE_KEYS and body["house"]:
            keys.add(AK.in_house_key(key, body["house"]))
    for key, angle in (angles or {}).items():
        if key in AK.IN_SIGN_KEYS:
            keys.add(AK.in_sign_key(key, angle["sign"]))
    pairs = {id(a): found for a in r["aspects"] if (found := readable_pair(a))}
    keys |= {AK.pair_key(*found) for found in pairs.values()}
    notes = texts.astro_keynotes(keys)

    def point(key: str, data: dict) -> dict:
        return _compact(
            {
                "point": AL.name_of(key),
                "key": key,
                "sign": _sign(data["sign"]),
                "sign_key": data["sign"],
                "degree": dms(data["degree"]),
                "house": data.get("house"),
                "retrograde": data.get("retrograde"),
                "dignities": [AL.label(AL.DIGNITIES, d) for d in data.get("dignities", [])],
                "in_sign": notes.get(AK.in_sign_key(key, data["sign"])) if key in AK.IN_SIGN_KEYS else "",
                "in_house": notes.get(AK.in_house_key(key, data["house"])) if data.get("house") else "",
            }
        )

    aspects = []
    for aspect in r["aspects"]:
        if not aspect["major"] and aspect["orb"] > MINOR_ORB:
            continue
        found = pairs.get(id(aspect))
        aspects.append(
            _compact(
                {"aspect": _aspect_line(aspect), "keynote": notes.get(AK.pair_key(*found)) if found else ""}
            )
        )
    balance = r["balance"]
    return _compact(
        {
            **person_header(subject),
            "settings": "Tropikal zodyak, Placidus evleri, gerçek Ay düğümü, ortalama Lilith.",
            "house_system_used": natal.house_system_used
            if houses and natal.house_system_used != "placidus"
            else "",
            "big_three": {
                "sun": _sign(bodies["sun"]["sign"]),
                "moon": _sign(bodies["moon"]["sign"]),
                "rising": _sign(angles["asc"]["sign"]) if angles else "bilinmiyor",
            },
            "points": [point(k, v) for k, v in bodies.items()],
            "angles": [point(k, angles[k]) for k in ("asc", "mc")] if angles else [],
            "houses": [
                f"{n}. ev: {dms(c['degree'])} {_sign(c['sign'])}"
                for n, c in enumerate(houses["cusps"], start=1)
            ]
            if houses
            else [],
            "aspects": aspects,
            "elements": {
                AL.label(AL.ELEMENTS, k): [AL.name_of(b) for b in v] for k, v in balance["elements"].items()
            },
            "modalities": {
                AL.label(AL.MODALITIES, k): [AL.name_of(b) for b in v]
                for k, v in balance["modalities"].items()
            },
            "hemispheres": {
                AL.label(AL.HEMISPHERES, k): [AL.name_of(b) for b in v]
                for k, v in (balance.get("hemispheres") or {}).items()
            },
            "stelliums": [
                f"{_sign(s['key']) if s['by'] == 'sign' else str(s['key']) + '. ev'}: "
                + ", ".join(AL.name_of(b) for b in s["bodies"])
                for s in r["stelliums"]
            ],
            "chart_ruler": AL.name_of(r["chart_ruler"]["modern"]) if r.get("chart_ruler") else "",
            "uncertain": _uncertain(natal.uncertainty),
        }
    )


def transits(subject: Subject, at: datetime) -> dict:
    natal = subject.natal()
    data = astro.transits_for(natal, at)
    sky = data["transits"]
    contacts = sorted((a for a in sky["aspects"] if a["orb"] <= CONTACT_ORB), key=lambda a: a["orb"])
    return _compact(
        {
            **person_header(subject),
            "moment": timezone.localtime(at).strftime("%Y-%m-%d %H:%M"),
            "how_to_read": "'transit_aspects' içinde ilk nokta gökyüzündeki gezegen, ikincisi doğum haritasındaki nokta.",
            "sky": [
                _compact(
                    {
                        "point": AL.name_of(k),
                        "position": f"{dms(b['degree'])} {_sign(b['sign'])}",
                        "natal_house": b.get("house"),
                        "retrograde": b.get("retrograde"),
                    }
                )
                for k, b in sky["bodies"].items()
            ],
            "transit_aspects": [_aspect_line(a, ("transit", "doğum")) for a in contacts[:MAX_CONTACTS]],
            "slow_transits_next_year": [
                _compact(
                    {
                        "transit": f"{AL.name_of(t['body'])} {AL.label(AL.ASPECTS, t['aspect']).lower()} "
                        f"doğum {AL.name_of(t['target'])}",
                        "from": _local(t["start"]),
                        "until": _local(t["end"]),
                        "already_running": t["starts_before"],
                        "exact": [_local(x) for x in t["exact"]],
                    }
                )
                for t in data["timeline"]
            ],
            "uncertain": _uncertain(natal.uncertainty),
        }
    )


def synastry(first: Subject, second: Subject) -> dict:
    result = astro.compute_synastry_result([first.natal(), second.natal()])
    names = (first.label, second.label)
    contacts = sorted((a for a in result["aspects"] if a["orb"] <= CONTACT_ORB), key=lambda a: a["orb"])
    scores = compatibility.score(result["aspects"])
    overlays = result.get("overlays") or {}

    def overlay(key: str, guest: str, host: str) -> list[str]:
        houses = overlays.get(key) or {}
        return [f"{guest} {AL.name_of(p)} → {host} {h}. evinde" for p, h in houses.items() if h]

    return _compact(
        {
            "people": [person_header(first), person_header(second)],
            "how_to_read": "Her açıda ilk nokta birinci kişinin, ikincisi ikinci kişinin.",
            "harmony": {
                "harmony_pct": scores["harmony_pct"],
                "tension_pct": scores["tension_pct"],
                "band": AL.label(AL.HARMONY_BANDS, scores["harmony_band"]),
                "intensity": AL.label(AL.INTENSITIES, scores["intensity"]),
                "areas": [
                    f"{AL.label(AL.AREAS, a['key'])}: %{a['score']} ({AL.label(AL.AREA_BANDS, a['band'])})"
                    for a in scores["areas"]
                ],
            },
            "aspects": [_aspect_line(a, names) for a in contacts[:MAX_CONTACTS]],
            "tones": result.get("tones"),
            "house_overlays": overlay("a_in_b", *names) + overlay("b_in_a", names[1], names[0]),
        }
    )


# --- Human Design ----------------------------------------------------------------------


def _activation(act: dict) -> str:
    text = f"{act['gate']}.{act['line']}"
    if act.get("fixing"):
        text += f" ({HL.label(HL.FIXING, act['fixing'])})"
    return text


def _sides(sources) -> str:
    sides = {s.split(":")[-1] for s in sources}
    names = {"p": "kişilik", "d": "tasarım", "t": "transit"}
    return "+".join(names.get(s, s) for s in sorted(sides, key="pdt".find))


def _hd_uncertain(uncertainty: dict | None) -> dict:
    """What changes across the possible birth times: options with their share, and activations."""
    if not uncertainty:
        return {}
    attributes = {
        key: [f"{o['value']} (%{round(o['share'] * 100)})" for o in options]
        for key, options in uncertainty.get("attributes", {}).items()
        if len(options) > 1
    }
    return _compact(
        {"attributes": attributes, "changing_activations": uncertainty.get("changing_activations")}
    )


def _centers(states: dict) -> dict:
    return {HL.label(HL.CENTERS, k): HL.label(HL.CENTER_STATES, v) for k, v in states.items()}


def _channels(channels: list[dict]) -> list[dict]:
    names = texts.hd_titles("channel", [c["key"] for c in channels])
    notes = texts.hd_keynotes("channel", [c["key"] for c in channels])
    return [
        _compact(
            {
                "channel": names.get(c["key"], c["key"]),
                "key": c["key"],
                "circuit": HL.label(HL.CIRCUITS, c["circuit"]),
                "type": HL.label(HL.CHANNEL_TYPES, c["type"]),
                "keynote": notes.get(c["key"]),
            }
        )
        for c in channels
    ]


def human_design(subject: Subject) -> dict:
    design = subject.design()
    a = design.analysis
    gate_keys = list(a["gates"])
    gate_names = texts.hd_titles("gate", gate_keys)
    gate_notes = texts.hd_keynotes("gate", gate_keys)
    cross = a["cross"]
    head = {
        "type": texts.hd_keynotes("type", [a["type"]]).get(a["type"]),
        "authority": texts.hd_keynotes("authority", [a["authority"]]).get(a["authority"]),
        "profile": texts.hd_keynotes("profile", [a["profile"]]).get(a["profile"]),
        "definition": texts.hd_keynotes("definition", [a["definition"]]).get(a["definition"]),
    }
    return _compact(
        {
            **person_header(subject),
            "type": HL.label(HL.TYPES, a["type"]),
            "type_key": a["type"],
            "projector_kind": HL.label(HL.PROJECTOR_KINDS, a["projector_kind"])
            if a.get("projector_kind")
            else "",
            "strategy": HL.label(HL.STRATEGIES, a["strategy"]),
            "signature": HL.label(HL.SIGNATURES, a["signature"]),
            "not_self": HL.label(HL.NOT_SELF, a["not_self"]),
            "authority": HL.label(HL.AUTHORITIES, a["authority"]),
            "authority_key": a["authority"],
            "profile": str(HL.profile_term(a["profile"])),
            "profile_key": a["profile"],
            "definition": HL.label(HL.DEFINITIONS, a["definition"])
            + (f" ({HL.label(HL.SPLIT_KINDS, a['split_kind'])})" if a.get("split_kind") else ""),
            "definition_key": a["definition"],
            "bridge_gates": a.get("bridge_gates"),
            "incarnation_cross": HL.cross_title(cross["angle"], cross["family_en"], cross.get("number")),
            "cross_key": cross["key"],
            "cross_gates": cross["gates"],
            "keynotes": _compact(head),
            "centers": _centers(a["centers"]),
            "channels": _channels(a["channels"]),
            "gates": [
                _compact(
                    {
                        "gate": gate_names.get(g, g),
                        "number": int(g),
                        "side": _sides(sides),
                        "hanging": int(g) in a["hanging_gates"],
                        "keynote": gate_notes.get(g),
                    }
                )
                for g, sides in sorted(a["gates"].items(), key=lambda x: int(x[0]))
            ],
            "activations": {
                side: {
                    HL.label(HL.PLANETS, body): _activation(act)
                    for body, act in design.activations[side].items()
                }
                for side in ("personality", "design")
            },
            "variables": a["variables"].get("notation", ""),
            "variables_detail": {
                HL.label(HL.VARIABLES, k): v for k, v in a["variables"].items() if isinstance(v, dict)
            },
            "circuitry": {HL.label(HL.CIRCUITS, k): v for k, v in a["circuitry"].items()},
            "uncertain": _hd_uncertain(design.uncertainty),
        }
    )


def _connections(result: dict, names: tuple[str, str]) -> list[str]:
    holders = {"A": names[0], "B": names[1]}
    titles = texts.hd_titles("channel", [c["channel"] for c in result["connections"]])
    out = []
    for c in result["connections"]:
        line = f"{titles.get(c['channel'], c['channel'])}: {HL.label(HL.CONNECTIONS, c['kind'])}"
        if c.get("holder"):
            line += f" (kanalı tek başına taşıyan: {holders[c['holder']]})"
        out.append(line)
    return out


def hd_transit(at: datetime, subject: Subject | None = None) -> dict:
    sky = compute_transit(get_provider(), at)
    out = {
        "moment": timezone.localtime(at).strftime("%Y-%m-%d %H:%M"),
        "activations": {
            HL.label(HL.PLANETS, body): _activation(act) for body, act in sky["activations"].items()
        },
        "transit_channels": _channels(sky["channels"]),
        "transit_centers": _centers(sky["centers"]),
    }
    if subject is not None:
        design = subject.design()
        joined = compute_composite(design.as_result(), sky)
        own = design.analysis["centers"]
        out |= {
            **person_header(subject),
            "connections": _connections(joined, (subject.label, "transit")),
            "centers_defined_by_transit": [
                HL.label(HL.CENTERS, k)
                for k, v in joined["centers"].items()
                if v == "defined" and own.get(k) != "defined"
            ],
            "uncertain": _hd_uncertain(design.uncertainty),
        }
    return _compact(out)


def hd_group(subjects: list[Subject]) -> dict:
    designs = [s.design() for s in subjects]
    people = [person_header(s) for s in subjects]
    if len(subjects) == 2:
        result = hd.compute_group(hd.COMPOSITE, designs)
        names = (subjects[0].label, subjects[1].label)
        return _compact(
            {
                "kind": "kompozit (iki kişilik bağlantı haritası)",
                "people": people,
                "composite_type": HL.label(HL.TYPES, result["composite_type"]),
                "connection_theme": result["connection_theme"] + " (tanımlı-tanımsız merkez sayısı)",
                "counts": {HL.label(HL.CONNECTIONS, k): v for k, v in result["counts"].items()},
                "connections": _connections(result, names),
                "centers": _centers(result["centers"]),
                "definition": HL.label(HL.DEFINITIONS, result["definition"]),
            }
        )
    result = hd.compute_group(hd.PENTA, designs)
    labels = [s.label for s in subjects]
    titles = texts.hd_titles("channel", [c["channel"] for c in result["channels"]])
    return _compact(
        {
            "kind": f"penta ({len(subjects)} kişilik grup)",
            "people": people,
            "channels": [
                _compact(
                    {
                        "channel": titles.get(c["channel"], c["channel"]),
                        "zone": HL.label(HL.PENTA_ZONES, c["zone"]),
                        "defined": c["defined"] or None,
                        "held_alone_by": [labels[i] for i in c["held_by_one"]],
                    }
                )
                for c in result["channels"]
            ],
            "gates": {g: [labels[i] for i in who] for g, who in result["gates"].items()},
            "gaps": result["gaps"],
            "upper_complete": result["upper_complete"],
            "lower_complete": result["lower_complete"],
        }
    )

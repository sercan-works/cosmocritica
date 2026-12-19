"""The synastry reading: two people's charts read against each other, in plain words.

The synastry chart's default view (the wheel, the aspect tables and the overlay
tables are on the technical view, ``presenters.synastry_context``). It opens on the
scores: harmony against tension, how much the charts touch, and the six life areas
of :mod:`.engine.compatibility`, each with its band text. Then every scored contact
is a message that names the two people ("Mehmet, Ayşe’nin duygularına…"), listed
under each area it counts in. Last, the house overlays: each person's planets in the
other's houses, read the same way ("Mehmet, Ayşe’nin ev hayatına…"). The overlays
need the host's birth time and add nothing to the scores.
"""

from __future__ import annotations

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from cosmocritica.charts.models import ChartMember
from cosmocritica.core.turkish import inflect

from . import kb_keys as K
from . import labels as L
from . import named
from .engine import compatibility as C
from .engine.data.aspects import TONE
from .models import PersonNatal
from .presenters import TONE_CLASS, headline
from .reading import Text, birth_line, load_texts, strength

#: Messages shown up front in an area: the tight ones, and never fewer than this.
MIN_SHOWN = 3
TIGHT_ORB = 3.0
#: Strongest contacts listed in the summary.
TOP_CONTACTS = 3
#: Below this gap between the best and the hardest area, no area stands out.
EVEN_GAP = 10
#: A contact's harmony share → what it adds to the score.
EFFECTS = ((0.7, "harmony"), (0.31, "mixed"))
#: Overlay planets folded away: slow movers, read after the personal and social planets.
SLOW_PLANETS = frozenset({"uranus", "neptune", "pluto"})
#: A house that holds this many of the other person's planets is called out.
FOCUS_PLANETS = 3
#: Overlay directions in the stored result: (key, guest index, host index).
OVERLAYS = (("a_in_b", 0, 1), ("b_in_a", 1, 0))
EFFECT_LABELS = {
    "harmony": gettext_lazy("Uyumu besler"),
    "mixed": gettext_lazy("Hem çeker hem zorlar"),
    "tension": gettext_lazy("Gerilim yaratır"),
}


def needed_keys(scores: dict, overlays: dict | None = None) -> set[str]:
    keys = {K.syn_all_key(scores["harmony_band"])}
    for overlay in (overlays or {}).values():
        for planet, house in (overlay or {}).items():
            if planet in K.PLANET_KEYS and house:
                keys |= {K.syn_house_key(planet, house), K.house_key(house)}
    keys |= {K.syn_area_key(area["key"], area["band"]) for area in scores["areas"]}
    for contact in scores["contacts"]:
        aspect = contact["aspect"]
        first, second = C.ordered(aspect["a"], aspect["b"])
        keys |= {K.syn_pair_key(first, second, TONE[aspect["aspect"]]), K.aspect_key(aspect["aspect"])}
    return keys


def effect(contact: dict) -> str:
    share = contact["harmony"] / contact["weight"] if contact["weight"] else 0.5
    for limit, key in EFFECTS:
        if share >= limit:
            return key
    return "tension"


def side(point: str, name: str, person: int) -> dict:
    term = L.BODIES.get(point) or L.ANGLES[point]
    return {
        "key": point,
        "symbol": term.symbol,
        "label": L.name_of(point),
        "person": person,
        "owner": name,
        "owned": f"{inflect(name, 'nin')} {L.label(L.OWNED, point)}",
    }


class MessageBuilder:
    def __init__(self, names: tuple[str, str], texts: dict[str, Text]):
        self.names, self.texts = names, texts

    def _filled(self, text: Text | None, owners: dict[str, str]) -> Text | None:
        if text is None:
            return None
        return Text(named.fill(text.keynote, owners), named.fill(text.summary, owners), text.in_review)

    def build(self, contact: dict) -> dict:
        """One contact as a message; ``a`` in the aspect is person A's point, ``b`` person B's."""
        aspect = contact["aspect"]
        point_a, point_b, kind = aspect["a"], aspect["b"], aspect["aspect"]
        sides = [side(point_a, self.names[0], 1), side(point_b, self.names[1], 2)]
        # The text's {a} owns the key's first point: swap when that is person B's.
        if C.ordered(point_a, point_b) != (point_a, point_b):
            sides.reverse()
        first, second = sides
        owners = {"a": first["owner"], "b": second["owner"]}
        text = self.texts.get(K.syn_pair_key(first["key"], second["key"], TONE[kind]))
        how = effect(contact)
        filled = self._filled(text, owners)
        aspect_text = None if text else self.texts.get(K.aspect_key(kind))
        fallback = filled or aspect_text
        return {
            "key": f"{point_a}-{point_b}",
            "sides": sides,
            "aspect": L.label(L.ASPECTS, kind),
            "symbol": L.ASPECTS[kind].symbol,
            "tone": TONE_CLASS.get(kind, ""),
            "orb": aspect["orb"],
            "strength": strength(aspect["orb"]),
            "weight": contact["weight"],
            "effect": how,
            "effect_label": str(EFFECT_LABELS[how]),
            "areas": contact["areas"],
            "text": filled,
            "aspect_text": aspect_text,
            "keynote": fallback.keynote if fallback else "",
        }


def split(messages: list[dict]) -> tuple[list[dict], list[dict]]:
    """As many up front as there are tight contacts (at least a few), the rest behind
    "daha hafif temaslar"; ``messages`` come heaviest first."""
    tight = sum(m["orb"] < TIGHT_ORB for m in messages)
    shown = max(tight, MIN_SHOWN)
    return messages[:shown], messages[shown:]


def area_sections(scores: dict, messages: list[dict], texts: dict[str, Text]) -> list[dict]:
    sections = []
    for area in scores["areas"]:
        key, band = area["key"], area["band"]
        # Heaviest first, as in the summary's strongest contacts (``contacts`` is already in that order).
        own = [messages[i] for i in area["contacts"]]
        main, more = split(own)
        sections.append(
            {
                "key": key,
                "anchor": f"alan-{key}",
                "label": L.label(L.AREAS, key),
                "question": L.label(L.AREA_QUESTIONS, key),
                "points": L.label(L.AREA_POINTS, key),
                "score": area["score"],
                "band": band,
                "band_label": L.label(L.AREA_BANDS, band),
                "text": texts.get(K.syn_area_key(key, band)),
                "count": len(own),
                "main": main,
                "more": more,
            }
        )
    return sections


def standouts(sections: list[dict]) -> dict:
    """The easiest and the hardest area, unless the scores sit close together."""
    active = [s for s in sections if s["band"] != "quiet"]
    if not active:
        return {"best": None, "hardest": None, "even": True}
    best = max(active, key=lambda s: s["score"])
    hardest = min(active, key=lambda s: s["score"])
    even = best["score"] - hardest["score"] < EVEN_GAP
    return {
        "best": None if even else best,
        "hardest": None if even or hardest["score"] >= C.HIGH_SCORE else hardest,
        "even": even,
    }


def tone_counts(messages: list[dict]) -> dict[str, int]:
    counts = {"harmony": 0, "mixed": 0, "tension": 0}
    for message in messages:
        counts[message["effect"]] += 1
    return counts


def summary(scores: dict, sections: list[dict], messages: list[dict], texts: dict[str, Text]) -> dict:
    band, intensity = scores["harmony_band"], scores["intensity"]
    return {
        "harmony_pct": scores["harmony_pct"],
        "tension_pct": scores["tension_pct"],
        "band": band,
        "band_label": L.label(L.HARMONY_BANDS, band),
        "text": texts.get(K.syn_all_key(band)),
        "intensity": intensity,
        "intensity_label": L.label(L.INTENSITIES, intensity),
        "intensity_note": L.label(L.INTENSITY_NOTES, intensity),
        "count": len(messages),
        "effects": tone_counts(messages),
        "top": messages[:TOP_CONTACTS],
        **standouts(sections),
    }


def person_card(member: ChartMember, natal: PersonNatal, number: int) -> dict:
    return {
        "number": number,
        "name": member.person.name,
        "birth_line": birth_line(member.person),
        "headline": headline(natal.result)[:3],
        "time_known": natal.time_known,
    }


def _owned_list(owner: str, planets: list[str]) -> str:
    """ "Mehmet’in Güneş’i, Venüs’ü ve Mars’ı"."""
    owned = [L.label(L.OWNED, p) for p in planets]
    joined = (
        owned[0]
        if len(owned) == 1
        else _("%(items)s ve %(last)s")
        % {
            "items": ", ".join(owned[:-1]),
            "last": owned[-1],
        }
    )
    return f"{inflect(owner, 'nin')} {joined}"


def overlay_section(
    overlay: dict[str, int] | None,
    guest: tuple[str, int],
    host: tuple[str, int, PersonNatal],
    texts: dict[str, Text],
) -> dict:
    """One direction of the overlays: the guest's planets in the host's houses."""
    (guest_name, guest_number), (host_name, host_number, host_natal) = guest, host
    section = {
        "guest": guest_name,
        "host": host_name,
        "guest_number": guest_number,
        "host_number": host_number,
        "title": _("%(guest)s gezegenleri %(host)s hayatında")
        % {"guest": inflect(guest_name, "nin"), "host": inflect(host_name, "nin")},
        "missing": overlay is None,
        "uncertain": overlay is not None and not host_natal.time_certain,
        "main": [],
        "more": [],
        "focus": [],
    }
    if overlay is None:
        return section
    owners = {"a": guest_name, "b": host_name}
    by_house: dict[int, list[str]] = {}
    for planet in K.PLANET_KEYS:
        house = overlay.get(planet)
        if not house:
            continue
        by_house.setdefault(house, []).append(planet)
        text = texts.get(K.syn_house_key(planet, house))
        area = texts.get(K.house_key(house))
        card = {
            "key": f"{guest_number}-{planet}",
            "planet": side(planet, guest_name, guest_number),
            "house": house,
            "host_house": _("%(host)s %(n)s. evi") % {"host": inflect(host_name, "nin"), "n": house},
            "area": area.keynote if area else "",
            "keynote": named.fill(text.keynote, owners) if text else "",
            "summary": named.fill(text.summary, owners) if text else "",
        }
        section["more" if planet in SLOW_PLANETS else "main"].append(card)
    for house, planets in sorted(by_house.items()):
        if len(planets) >= FOCUS_PLANETS:
            area = texts.get(K.house_key(house))
            section["focus"].append(
                {
                    "house": house,
                    "area": area.keynote if area else "",
                    "line": _("%(host)s %(n)s. evi öne çıkıyor: %(planets)s burada.")
                    % {
                        "host": inflect(host_name, "nin"),
                        "n": house,
                        "planets": _owned_list(guest_name, planets),
                    },
                }
            )
    return section


def overlay_sections(
    pairs: list[tuple[ChartMember, PersonNatal]], overlays: dict, texts: dict[str, Text]
) -> list[dict]:
    names = [m.person.name for m, _n in pairs]
    return [
        overlay_section(
            overlays.get(key),
            (names[g], g + 1),
            (names[h], h + 1, pairs[h][1]),
            texts,
        )
        for key, g, h in OVERLAYS
    ]


def sections_nav(areas: list[dict]) -> list[dict]:
    return [
        {"id": "ozet", "label": _("Özet")},
        *({"id": a["anchor"], "label": a["label"]} for a in areas),
        {"id": "evler", "label": _("Ev yerleşimleri")},
    ]


def synastry_reading_context(pairs: list[tuple[ChartMember, PersonNatal]], result: dict) -> dict:
    (ma, na), (mb, nb) = pairs
    names = (ma.person.name, mb.person.name)
    scores = C.score(result["aspects"])
    overlays = result.get("overlays") or {}
    texts = load_texts(needed_keys(scores, overlays))
    builder = MessageBuilder(names, texts)
    messages = [builder.build(c) for c in scores["contacts"]]
    areas = area_sections(scores, messages, texts)
    return {
        "names": names,
        "people": [person_card(m, n, i) for i, (m, n) in enumerate(pairs, start=1)],
        "summary": summary(scores, areas, messages, texts),
        "areas": areas,
        "overlays": overlay_sections(pairs, overlays, texts),
        "sections": sections_nav(areas),
        "time_known": na.time_known and nb.time_known,
        "time_certain": na.time_certain and nb.time_certain,
        "in_review": any(t.in_review for t in texts.values()),
    }

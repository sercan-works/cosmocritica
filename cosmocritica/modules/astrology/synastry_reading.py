"""The synastry reading: two people's charts read against each other, in plain words.

The synastry chart's default view (the wheel, the aspect tables and the house
overlays are on the technical view, ``presenters.synastry_context``). It opens on
the scores: harmony against tension, how much the charts touch, and the six life
areas of :mod:`.engine.compatibility`, each with its band text. Then every scored
contact is a message that names the two people ("Mehmet, Ayşe’nin duygularına…"),
listed under each area it counts in.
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
EFFECT_LABELS = {
    "harmony": gettext_lazy("Uyumu besler"),
    "mixed": gettext_lazy("Hem çeker hem zorlar"),
    "tension": gettext_lazy("Gerilim yaratır"),
}


def needed_keys(scores: dict) -> set[str]:
    keys = {K.syn_all_key(scores["harmony_band"])}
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


def sections_nav(areas: list[dict]) -> list[dict]:
    return [
        {"id": "ozet", "label": _("Özet")},
        *({"id": a["anchor"], "label": a["label"]} for a in areas),
    ]


def synastry_reading_context(pairs: list[tuple[ChartMember, PersonNatal]], result: dict) -> dict:
    (ma, na), (mb, nb) = pairs
    names = (ma.person.name, mb.person.name)
    scores = C.score(result["aspects"])
    texts = load_texts(needed_keys(scores))
    builder = MessageBuilder(names, texts)
    messages = [builder.build(c) for c in scores["contacts"]]
    areas = area_sections(scores, messages, texts)
    return {
        "names": names,
        "people": [person_card(m, n, i) for i, (m, n) in enumerate(pairs, start=1)],
        "summary": summary(scores, areas, messages, texts),
        "areas": areas,
        "sections": sections_nav(areas),
        "time_known": na.time_known and nb.time_known,
        "time_certain": na.time_certain and nb.time_certain,
        "in_review": any(t.in_review for t in texts.values()),
    }

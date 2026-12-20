"""The tools Claude may call. Each runs our own engines or reads our own texts.

The list is fixed and always sent in the same order: it is part of the cached prompt prefix,
and preserved thinking needs it unchanged for the whole conversation. Inputs are validated
here (the tools stream eagerly, so the API does not validate them), and every failure goes
back to Claude as an ``is_error`` result it can act on.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from django.db.models import Q
from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from cosmocritica.geo.search import search_cities
from cosmocritica.modules.astrology import services as astro

from . import facts, texts
from .subjects import Birth, Subject, Subjects, ToolError

logger = logging.getLogger(__name__)


# --- inputs ------------------------------------------------------------------------------


class Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class SubjectRef(Strict):
    person_id: UUID | None = None
    name: str = Field("", max_length=120)
    birth_date: dt.date | None = None
    birth_time: dt.time | None = None
    time_accuracy: Literal["exact", "approx", "unknown"] = "exact"
    time_window_minutes: int = Field(0, ge=0, le=720)
    city_id: int | None = None
    dst_fold: Literal[0, 1] | None = None

    @model_validator(mode="after")
    def _one_form(self):
        if self.person_id is None and (self.birth_date is None or self.city_id is None):
            raise ValueError("person_id, ya da birth_date ve city_id gerekli")
        return self

    def resolve(self, subjects: Subjects) -> Subject:
        if self.person_id is not None:
            return subjects.saved(self.person_id)
        if self.birth_date is None or self.city_id is None:  # the validator rules this out
            raise ToolError("person_id, ya da birth_date ve city_id gerekli")
        return subjects.birth(
            Birth(
                birth_date=self.birth_date,
                city_id=self.city_id,
                birth_time=self.birth_time if self.time_accuracy != "unknown" else None,
                time_accuracy=self.time_accuracy,
                time_window_minutes=self.time_window_minutes,
                name=self.name,
                dst_fold=self.dst_fold,
            )
        )


class ListPeople(Strict):
    query: str = Field("", max_length=120)


class FindCity(Strict):
    query: str = Field(min_length=2, max_length=120)


class OneSubject(Strict):
    subject: SubjectRef


class Transits(Strict):
    subject: SubjectRef
    date: dt.date | None = None


class Pair(Strict):
    first: SubjectRef
    second: SubjectRef


class HDTransit(Strict):
    date: dt.date | None = None
    subject: SubjectRef | None = None


class Group(Strict):
    subjects: list[SubjectRef] = Field(min_length=2, max_length=5)


class ReadTexts(Strict):
    keys: list[str] = Field(min_length=1, max_length=texts.MAX_KEYS)


# --- implementations ---------------------------------------------------------------------


@dataclass
class Context:
    """What the tools of one message share: the asking account and its resolved people."""

    user: object
    subjects: Subjects

    @classmethod
    def for_user(cls, user) -> Context:
        return cls(user, Subjects(user))


def _moment(day: dt.date | None) -> dt.datetime:
    if day is not None and not (astro.TRANSIT_RANGE[0] <= day <= astro.TRANSIT_RANGE[1]):
        raise ToolError("Tarih 1900–2099 arasında olmalı.")
    return astro.transit_moment(day)


def list_people(ctx: Context, args: ListPeople) -> dict:
    from cosmocritica.core.registry import registry

    people = ctx.subjects.people().order_by("-is_self", "name")
    if args.query:
        people = people.filter(Q(name__icontains=args.query))
    people = list(people[:50])
    summaries: dict[int, list[str]] = {p.pk: [] for p in people}
    for module in registry.enabled():
        if module.person_summarizer:
            for pk, text in module.person_summarizer(people).items():
                if text:
                    summaries[pk].append(text)
    return {
        "people": [
            facts._compact(
                {
                    "person_id": str(p.public_id),
                    "name": p.name,
                    "self": p.is_self,
                    "birth_date": p.birth_date.isoformat(),
                    "birth_time": p.birth_time.strftime("%H:%M") if p.birth_time else "",
                    "time_accuracy": p.time_accuracy,
                    "summary": " · ".join(summaries[p.pk]),
                }
            )
            for p in people
        ],
        "note": "" if people else "Kayıtlı kişi bulunamadı.",
    }


def find_city(ctx: Context, args: FindCity) -> dict:
    cities = search_cities(args.query, limit=8)
    return {
        "cities": [
            {"city_id": c.pk, "name": c.display_name, "timezone": c.timezone, "population": c.population}
            for c in cities
        ],
        "note": "Birden çok aday varsa hangisi olduğunu kişiye sorun." if len(cities) > 1 else "",
    }


def natal_chart(ctx: Context, args: OneSubject) -> dict:
    return facts.natal(args.subject.resolve(ctx.subjects))


def transits(ctx: Context, args: Transits) -> dict:
    return facts.transits(args.subject.resolve(ctx.subjects), _moment(args.date))


def synastry(ctx: Context, args: Pair) -> dict:
    return facts.synastry(args.first.resolve(ctx.subjects), args.second.resolve(ctx.subjects))


def human_design_chart(ctx: Context, args: OneSubject) -> dict:
    return facts.human_design(args.subject.resolve(ctx.subjects))


def human_design_transit(ctx: Context, args: HDTransit) -> dict:
    subject = args.subject.resolve(ctx.subjects) if args.subject else None
    return facts.hd_transit(_moment(args.date), subject)


def human_design_group(ctx: Context, args: Group) -> dict:
    return facts.hd_group([ref.resolve(ctx.subjects) for ref in args.subjects])


def read_site_texts(ctx: Context, args: ReadTexts) -> dict:
    return {"texts": texts.read(args.keys)}


# --- definitions -------------------------------------------------------------------------

SUBJECT_SCHEMA = {
    "type": "object",
    "description": (
        "Whose chart: either person_id of a saved person (from list_people), or birth data typed "
        "in the chat (birth_date + city_id from find_city, plus birth_time when known)."
    ),
    "properties": {
        "person_id": {"type": "string", "description": "person_id from list_people."},
        "name": {"type": "string", "description": "Label for a person given by birth data (optional)."},
        "birth_date": {"type": "string", "description": "Birth date, YYYY-MM-DD."},
        "birth_time": {
            "type": "string",
            "description": "Local clock time at the birthplace, HH:MM (24h). Omit when unknown.",
        },
        "time_accuracy": {
            "type": "string",
            "enum": ["exact", "approx", "unknown"],
            "description": "How sure the birth time is. Default exact; unknown when no time is given.",
        },
        "time_window_minutes": {
            "type": "integer",
            "description": "For approx: plus/minus minutes (default 60).",
        },
        "city_id": {"type": "integer", "description": "city_id from find_city."},
        "dst_fold": {
            "type": "integer",
            "enum": [0, 1],
            "description": "Only when a tool reported that the local time occurred twice at a DST change: "
            "0 = the first (summer time), 1 = the second.",
        },
    },
}
DATE_SCHEMA = {
    "type": "string",
    "description": "Day to look at, YYYY-MM-DD (1900–2099). Omit for right now.",
}


@dataclass(frozen=True)
class Tool:
    name: str
    label: str  # shown on the chat page while the tool runs
    description: str
    properties: dict
    required: tuple[str, ...]
    model: type[BaseModel]
    func: Callable[[Context, BaseModel], dict]

    def definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "eager_input_streaming": True,
            "input_schema": {
                "type": "object",
                "properties": self.properties,
                "required": list(self.required),
            },
        }


TOOLS: tuple[Tool, ...] = (
    Tool(
        "list_people",
        "Kişileriniz",
        "List the people saved in the user's own account, with their person_id, birth date and a one-line "
        "summary (Human Design type/profile, Sun sign…). Call this first whenever the user names a person "
        "('Ayşe', 'annem', 'ben') so you can pass that person's person_id to the chart tools. "
        "'self' marks the user's own record.",
        {"query": {"type": "string", "description": "Part of a name to filter by (optional)."}},
        (),
        ListPeople,
        list_people,
    ),
    Tool(
        "find_city",
        "Şehir arama",
        "Find a birthplace in the site's city database and get its city_id, needed for charts from birth "
        "data typed in the chat. Turkish and English names work ('İzmir', 'Londra').",
        {"query": {"type": "string", "description": "City name, optionally with country."}},
        ("query",),
        FindCity,
        find_city,
    ),
    Tool(
        "astrology_natal_chart",
        "Doğum haritası",
        "Western natal chart from the site's own engine: planets and points with sign, degree, house, "
        "retrograde and dignities; Ascendant, MC and house cusps (when the birth time is known); aspects; "
        "element/modality balance, stelliums, chart ruler; and the site's one-line keynote for each "
        "placement. Call it for any question about a person's natal astrology. Never work out "
        "positions yourself.",
        {"subject": SUBJECT_SCHEMA},
        ("subject",),
        OneSubject,
        natal_chart,
    ),
    Tool(
        "astrology_transits",
        "Transitler",
        "Transits to a person's natal chart on a day: where the planets are (and in which natal house), "
        "their aspects to natal points, and the slow-planet transits active over the following year with "
        "start, end and exact dates. Call it for questions about now, a coming period or a past date.",
        {"subject": SUBJECT_SCHEMA, "date": DATE_SCHEMA},
        ("subject",),
        Transits,
        transits,
    ),
    Tool(
        "astrology_synastry",
        "Sinastri",
        "Synastry between two people: aspects between their charts, house overlays, and the site's harmony "
        "scores overall and per life area. Call it for relationship or compatibility questions in astrology.",
        {"first": SUBJECT_SCHEMA, "second": SUBJECT_SCHEMA},
        ("first", "second"),
        Pair,
        synastry,
    ),
    Tool(
        "human_design_chart",
        "Human Design haritası",
        "A person's Human Design chart from the site's own engine: type, strategy, signature, not-self "
        "theme, authority, profile, definition, incarnation cross, the nine centres (defined/undefined/"
        "open), channels, gates (personality/design, hanging), planetary activations (gate.line), "
        "variables and circuitry, with the site's keynotes. Call it for any Human Design question about a "
        "person.",
        {"subject": SUBJECT_SCHEMA},
        ("subject",),
        OneSubject,
        human_design_chart,
    ),
    Tool(
        "human_design_transit",
        "Human Design transiti",
        "The Human Design transit on a day: planetary gate activations and the channels and centres the sky "
        "defines. With a subject it also shows which channels the transit completes with that person's chart "
        "and which of their centres it temporarily defines.",
        {"date": DATE_SCHEMA, "subject": SUBJECT_SCHEMA},
        (),
        HDTransit,
        human_design_transit,
    ),
    Tool(
        "human_design_group",
        "Human Design ilişki / grup",
        "Human Design for several people: with 2 people the composite (connection) chart: electromagnetic, "
        "companionship, dominance and compromise channels, composite type and centres; with 3–5 people the "
        "penta (group dynamics): which penta channels are defined and by whom, and the gaps.",
        {
            "subjects": {
                "type": "array",
                "items": SUBJECT_SCHEMA,
                "minItems": 2,
                "maxItems": 5,
                "description": "2 people for a composite, 3–5 for a penta.",
            }
        },
        ("subjects",),
        Group,
        human_design_group,
    ),
    Tool(
        "read_site_texts",
        "Site metinleri",
        "Read the site's own interpretation texts (title, keynote, summary, longer text) by key, so your "
        "answer builds on what the site says. Keys: Human Design 'hd:type:<type_key>', "
        "'hd:authority:<authority_key>', 'hd:profile:3/5', 'hd:definition:<definition_key>', "
        "'hd:center:<head|ajna|throat|g|heart|spleen|solar_plexus|sacral|root>', 'hd:channel:34-20', "
        "'hd:gate:34', 'hd:gate_line:34.3', 'hd:line:3', 'hd:cross:<cross_key>', 'hd:variable:<key>'; "
        "astrology 'astro:in_sign:<point>:<sign>', 'astro:in_house:<point>:<house>', "
        "'astro:pair:<a>:<b>:<blend|soft|hard>' (blend = conjunction, soft = trine/sextile, hard = "
        "square/opposition), 'astro:sign:<sign>', 'astro:house:<n>', 'astro:body:<point>'. Points and "
        "signs use the English keys from the chart results (sun, moon, north_node…, aries…).",
        {
            "keys": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": texts.MAX_KEYS,
            }
        },
        ("keys",),
        ReadTexts,
        read_site_texts,
    ),
)
TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}


def definitions() -> list[dict]:
    return [tool.definition() for tool in TOOLS]


def label(name: str) -> str:
    tool = TOOLS_BY_NAME.get(name)
    return tool.label if tool else name


def _dump(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)


def run(name: str, raw_input, ctx: Context) -> tuple[str, bool]:
    """``(result text, is_error)`` for one tool call."""
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        return _dump({"error": f"Bilinmeyen araç: {name}"}), True
    if not isinstance(raw_input, dict):
        return _dump({"INVALID_JSON": _dump(raw_input)}), True
    try:
        args = tool.model.model_validate(raw_input)
    except ValidationError as exc:
        problems = [f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors()]
        return _dump({"error": "Geçersiz girdi", "problems": problems}), True
    try:
        return _dump(tool.func(ctx, args)), False
    except ToolError as exc:
        return _dump({"error": str(exc)}), True
    except Exception:
        logger.exception("Assistant tool %s failed", name)
        return _dump({"error": "Araç beklenmedik bir hatayla durdu."}), True


def now_text() -> str:
    """The date line each typed message carries (the system prompt itself never changes)."""
    now = timezone.localtime()
    return now.strftime("%Y-%m-%d %H:%M")

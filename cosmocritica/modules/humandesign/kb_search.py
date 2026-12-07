"""Knowledge-base search.

Postgres full-text search with the ``simple`` configuration over ``lower(unaccent(text))``,
so "isik", "Işık" and "IŞIK" all match; the query side is folded the same way by
:func:`tr_fold`. Every query term is a prefix (``gu`` finds "Güç"). Titles weigh most,
then keynotes, summaries and bodies.

Numbers jump straight to their entry: ``34`` → gate 34, ``57-34`` → channel 34-57,
``34.5`` → the fifth line of gate 34, ``4/1`` → profile 4/1.
"""

from __future__ import annotations

import operator
import re
from dataclasses import dataclass
from functools import reduce

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import F, Func, TextField, Value
from django.db.models.functions import Coalesce, Lower, NullIf
from django.utils.translation import get_language
from modeltranslation.utils import build_localized_fieldname

from cosmocritica.geo.normalize import tr_fold

from .engine.data.channels import CHANNELS
from .kb_sections import SECTIONS, gate_line_url, kb_url

MAX_QUERY = 100
MAX_TERMS = 6
PER_SECTION = 10
LIMIT = 40
CHANNEL_GATES = frozenset(row.gates for row in CHANNELS)
WEIGHTED_FIELDS = (("title", "A"), ("keynote", "B"), ("summary", "C"), ("body_md", "D"))


class Unaccent(Func):
    function = "unaccent"
    output_field = TextField()


@dataclass(frozen=True)
class Hit:
    section: str
    section_title: str
    title: str
    keynote: str
    url: str
    rank: float


def _text(name: str):
    """The field in the active language, falling back to the default language's column."""
    default = settings.MODELTRANSLATION_DEFAULT_LANGUAGE
    code = (get_language() or default).split("-")[0]
    column = F(build_localized_fieldname(name, default))
    if code == default or code not in dict(settings.LANGUAGES):
        return column
    return Coalesce(NullIf(F(build_localized_fieldname(name, code)), Value("")), column)


def _vector() -> SearchVector:
    return reduce(
        operator.add,
        (
            SearchVector(Lower(Unaccent(_text(name))), weight=weight, config="simple")
            for name, weight in WEIGHTED_FIELDS
        ),
    )


def to_tsquery(text: str) -> str:
    """Prefix terms joined with AND; ``tr_fold`` leaves only ``[a-z0-9 ]`` so the raw syntax is safe."""
    terms = tr_fold(text[:MAX_QUERY]).split()[:MAX_TERMS]
    return " & ".join(f"{term}:*" for term in terms)


def jump_url(text: str) -> str:
    q = text.strip()
    if match := re.fullmatch(r"(\d{1,2})", q):
        number = int(match[1])
        return kb_url("gate", number) if 1 <= number <= 64 else ""
    if match := re.fullmatch(r"(\d{1,2})\s*[-–]\s*(\d{1,2})", q):
        a, b = sorted((int(match[1]), int(match[2])))
        return kb_url("channel", f"{a}-{b}") if (a, b) in CHANNEL_GATES else ""
    if match := re.fullmatch(r"(\d{1,2})\.([1-6])", q):
        number = int(match[1])
        return gate_line_url(number, int(match[2])) if 1 <= number <= 64 else ""
    if match := re.fullmatch(r"([1-6])\s*/\s*([1-6])", q):
        return kb_url("profile", f"{match[1]}/{match[2]}")
    return ""


def search(text: str) -> list[Hit]:
    raw = to_tsquery(text)
    if not raw:
        return []
    query = SearchQuery(raw, search_type="raw", config="simple")
    hits: list[Hit] = []
    for order, (key, spec) in enumerate(SECTIONS.items()):
        rows = (
            spec.model.objects.annotate(document=_vector())
            .filter(document=query)
            .annotate(rank=SearchRank(F("document"), query))
            .order_by("-rank", "order")[:PER_SECTION]
        )
        hits += [
            Hit(key, str(spec.title), row.title, row.keynote, row.get_absolute_url(), row.rank - order * 1e-6)
            for row in rows
        ]
    hits.sort(key=lambda hit: -hit.rank)
    return hits[:LIMIT]

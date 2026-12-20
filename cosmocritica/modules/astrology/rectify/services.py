"""Rising-sign sessions: start, birth story, family, life events, questions, result, applying the time.

Every step rebuilds the engine's view of the session from what is stored (the person,
the anchors, the relatives' points, the events, the answers): a day of slices, the evidence, the
posterior. That keeps the
stored state small and makes a re-scored session match a fresh one exactly.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import cached_property
from zoneinfo import ZoneInfo

import numpy as np
from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.http import Http404
from django.utils import timezone as dj_timezone

from cosmocritica.astro.houses import compute_houses
from cosmocritica.astro.timeutil import AmbiguousTimeError, NonexistentTimeError
from cosmocritica.charts.forms import TIME_WINDOWS
from cosmocritica.charts.models import Chart, Person, TimeAccuracy
from cosmocritica.charts.services import (
    BirthData,
    Owner,
    PersonEntry,
    birth_window,
    person_from_entry,
    update_person,
)
from cosmocritica.core.ephemeris import get_provider
from cosmocritica.core.policy import Decision, PolicyDenied, enforce
from cosmocritica.legal.models import ConsentSource, DocumentKind
from cosmocritica.legal.services import record_consent

from .. import services as astro
from ..engine import rectification as R
from ..engine.zodiac import sign_of
from ..models import Rectification, RectificationStatus, RectificationTuning

MAX_ANCHORS = 4
#: Relatives per session, and per kinship.
MAX_RELATIVES = 8
KIN_LIMITS: dict[R.Kin, int] = {
    R.Kin.MOTHER: 1,
    R.Kin.FATHER: 1,
    R.Kin.SPOUSE: 2,
    R.Kin.SIBLING: 4,
    R.Kin.CHILD: 4,
}
#: Life events per session.
MAX_EVENTS = 8
#: Show time ranges only when the likeliest ones cover less than this share of the window.
RANGES_INFORMATIVE_SHARE = 0.6
#: The likeliest range must be at most this long (minutes) to set a birth time from it.
APPLY_MAX_RANGE_MINUTES = 8 * 60
#: The windows a person's approximate time may carry (what the birth-data form offers).
WINDOW_CHOICES: tuple[int, ...] = tuple(minutes for minutes, _ in TIME_WINDOWS)


class RelativeLimit(Exception):
    """No room for another relative (of that kinship)."""


class NotReady(Exception):
    """The result cannot set a birth time yet (no clear range, or a calibration session)."""


# --- lookup ---------------------------------------------------------------------------


def get_session(request, public_id) -> Rectification:
    session = (
        Rectification.objects.select_related("person")
        .filter(public_id=public_id, person__in=Person.objects.owned_by(request))
        .first()
    )
    if session is None:
        raise Http404
    return session


# --- tuning ---------------------------------------------------------------------------

TUNING_CACHE_KEY = "rectify:tuning:v1"


@dataclass(frozen=True)
class Tuning:
    """The active weights and switched-off questions (all 1 and none without an active row)."""

    weights: dict
    disabled: frozenset[str]
    pk: int | None = None

    @property
    def is_default(self) -> bool:
        return self.weights == R.tuning.default_weights() and not self.disabled


def active_tuning() -> Tuning:
    cached = cache.get(TUNING_CACHE_KEY)
    if cached is not None:
        return cached
    row = RectificationTuning.objects.filter(is_active=True).first()
    if row is None:
        tuning = Tuning(R.tuning.default_weights(), frozenset())
    else:
        disabled = frozenset(q for q in row.disabled_questions if q in R.BANK_BY_KEY)
        tuning = Tuning(R.tuning.clean_weights(row.weights), disabled, row.pk)
    cache.set(TUNING_CACHE_KEY, tuning, 300)
    return tuning


@receiver(post_save, sender=RectificationTuning)
@receiver(post_delete, sender=RectificationTuning)
def _forget_tuning(**kwargs) -> None:
    cache.delete(TUNING_CACHE_KEY)


# --- the engine's view of a session ---------------------------------------------------


def day_for(person: Person) -> R.DayClock:
    return R.day_clock(
        get_provider(),
        person.birth_date,
        person.tz_name,
        float(person.latitude),
        float(person.longitude),
        manual_offset_minutes=person.tz_override_minutes,
    )


def window_for(session: Rectification, day: R.DayClock) -> tuple[datetime, datetime]:
    """The person's own window when they gave an approximate time; otherwise the whole day."""
    if session.person.time_accuracy == TimeAccuracy.APPROX and not session.calibration:
        window = birth_window(session.person)
        if window is not None:
            return window
    return day.start_utc, day.end_utc - timedelta(minutes=1)


@dataclass
class Workspace:
    session: Rectification
    day: R.DayClock
    grid: R.Grid
    tuning: Tuning

    @cached_property
    def feats(self) -> dict:
        return R.features(self.grid)

    @cached_property
    def evidence(self) -> list[R.Evidence]:
        """What the session told, weighted by the active tuning."""
        return R.tuning.weighted(self.raw_evidence, self.tuning.weights)

    @cached_property
    def raw_evidence(self) -> list[R.Evidence]:
        """What the session told, as the engine builds it (every weight 1)."""
        items = [R.anchor_evidence(R.Anchor.from_dict(a), self.grid, self.day) for a in self.session.anchors]
        items += [R.echo_evidence(R.Relative.from_dict(r), self.grid) for r in self.session.relatives]
        items += [self._event(e) for e in self.session.events]
        for answer in self.session.answers:
            if answer["option"] == R.SKIP:
                continue
            question = R.BANK_BY_KEY[answer["question"]]
            items.append(R.answer_evidence(question, answer["option"], self.grid, self.feats))
        return items

    def _event(self, event: dict) -> R.Evidence:
        # The middle of the window stands in for the birth: the arc and the progressed
        # Moon barely move with the birth minute, and a trial never sees the real time.
        birth = self.grid.start_utc + (self.grid.end_utc - self.grid.start_utc) / 2
        start, end = event_window(self.session.person, event)
        start = max(start, birth + timedelta(days=1))
        timing = R.event_timing(get_provider(), birth, start, max(start, end), node_mode=astro.NODE_MODE)
        return R.event_evidence(R.LifeEvent(event["key"], event["kind"], timing), self.grid)

    @cached_property
    def posterior(self) -> R.Posterior:
        return R.infer(self.grid, self.evidence)

    def pick(self) -> R.Pick:
        asked = [a["question"] for a in self.session.answers]
        bank = [q for q in R.BANK if q.key not in self.tuning.disabled]
        return R.next_question(self.posterior, asked, answered=len(asked), bank=bank, feats=self.feats)

    def report(self) -> dict:
        """The engine's report, plus the shares before any evidence and the weights used."""
        report = R.explain(self.grid, self.evidence)
        prior = R.infer(self.grid).sign_shares()
        report["prior"] = [{"sign": sign, "p": round(p, 4)} for sign, p in prior.items()]
        report["weights"] = self.tuning.weights
        report["tuning"] = self.tuning.pk
        return report


def workspace(session: Rectification) -> Workspace:
    person = session.person
    day = day_for(person)
    start, end = window_for(session, day)
    grid = R.build_grid(
        get_provider(),
        start,
        end,
        float(person.latitude),
        float(person.longitude),
        house_system=astro.HOUSE_SYSTEM,
        node_mode=astro.NODE_MODE,
    )
    return Workspace(session=session, day=day, grid=grid, tuning=active_tuning())


# --- steps ----------------------------------------------------------------------------


def start(request, entry: PersonEntry, *, date_uncertain: bool) -> Rectification:
    enforce(request, "rectify.start")
    owner = Owner.from_request(request)
    if owner.user is None and owner.visitor is None:  # no cookie identity (e.g. automated client)
        raise PolicyDenied(Decision(False, "no_identity", "", 403))
    with transaction.atomic():
        person = person_from_entry(owner, entry, request)
        return Rectification.objects.create(
            person=person,
            calibration=person.time_accuracy == TimeAccuracy.EXACT,
            date_uncertain=date_uncertain,
            engine_version=R.RECTIFICATION_VERSION,
        )


def add_anchor(session: Rectification, anchor: R.Anchor, day: R.DayClock | None = None) -> str:
    """Store one more remembered fact and return its key.

    Raises UnavailableMarkError if that day has no such moment.
    """
    if len(session.anchors) >= MAX_ANCHORS:
        raise ValueError("Too many anchors.")
    used = {a["key"] for a in session.anchors}
    key = next(f"a{i}" for i in range(1, MAX_ANCHORS + 2) if f"a{i}" not in used)
    anchor = R.Anchor.from_dict({**anchor.to_dict(), "key": key})
    anchor.windows(day or day_for(session.person))  # every mark must exist on that day at that place
    session.anchors = [*session.anchors, anchor.to_dict()]
    session.save(update_fields=["anchors", "updated_at"])
    return key


def remove_anchor(session: Rectification, key: str) -> None:
    session.anchors = [a for a in session.anchors if a["key"] != key]
    fields = ["anchors", "updated_at"]
    if key in session.ai.get("accepted", []):
        # The key may be reused by a hand-made anchor: it no longer came from Claude.
        session.ai = {**session.ai, "accepted": [k for k in session.ai["accepted"] if k != key]}
        fields.append("ai")
    session.save(update_fields=fields)


# --- the Claude layer -----------------------------------------------------------------


def consent_ai(request, session: Rectification) -> None:
    """The person turned the Claude layer on for this session (legal: ``ai_rectify``)."""
    record_consent(
        request,
        DocumentKind.AI_RECTIFY,
        source=ConsentSource.CHART_FORM,
        metadata={"rectification": str(session.public_id)},
    )
    session.ai_consent_at = dj_timezone.now()
    session.save(update_fields=["ai_consent_at", "updated_at"])


def accept_proposals(session: Rectification, keys: list[str]) -> list[str]:
    """Add the picked proposals as anchors (in their order); the rest are dropped with them.

    Returns the new anchor keys. A proposal that no longer fits (no room, or the same as
    one added since) is skipped.
    """
    picked = set(keys)
    day = day_for(session.person)
    added = []
    for proposal in session.ai.get("proposals", []):
        if proposal["key"] not in picked or len(session.anchors) >= MAX_ANCHORS:
            continue
        try:
            added.append(add_anchor(session, R.Anchor.from_dict(proposal["anchor"]), day))
        except ValueError:  # UnavailableMarkError included
            continue
    session.ai = {
        **session.ai,
        "proposals": [],
        "notes": [],
        "accepted": [*session.ai.get("accepted", []), *added],
    }
    session.save(update_fields=["ai", "updated_at"])
    return added


def discard_proposals(session: Rectification) -> None:
    session.ai = {**session.ai, "proposals": [], "notes": []}
    session.save(update_fields=["ai", "updated_at"])


def go(session: Rectification, status: RectificationStatus) -> None:
    """Move between the steps (the views decide which moves a step allows)."""
    session.status = status
    session.save(update_fields=["status", "updated_at"])


def can_add_relative(session: Rectification, kin: R.Kin | str) -> bool:
    kin = R.Kin(kin)
    same = sum(r["kin"] == kin for r in session.relatives)
    return len(session.relatives) < MAX_RELATIVES and same < KIN_LIMITS[kin]


def add_relative(
    session: Rectification,
    kin: R.Kin | str,
    *,
    person: Person | None = None,
    birth_date: date | None = None,
    birth_time: time | None = None,
) -> None:
    """Store a relative's points, from a saved person or from a date (and maybe a clock time).

    Only the computed positions are kept, never the date: a relative is a third party,
    and the engine needs nothing else. A date alone is read as a day in the person's own
    time zone; a saved person brings their own time, window and place (and so, when
    precise enough, their Ascendant and Midheaven).
    """
    kin = R.Kin(kin)
    if not can_add_relative(session, kin):
        raise RelativeLimit(kin)
    latitude = longitude = None
    if person is not None:
        start, end = birth_window(person) or (person.birth_utc, person.birth_utc)
        latitude, longitude = float(person.latitude), float(person.longitude)
        time_known = person.time_accuracy != TimeAccuracy.UNKNOWN
    elif birth_date is not None:
        own = session.person
        zone = (own.tz_name, float(own.longitude), own.tz_override_minutes)
        if birth_time is not None:
            start = end = R.local_instant(birth_date, birth_time, *zone)
        else:
            start = R.local_instant(birth_date, time(0), *zone)
            end = R.local_instant(birth_date + timedelta(days=1), time(0), *zone) - timedelta(minutes=1)
        time_known = birth_time is not None
    else:
        raise ValueError("Give a saved person or a birth date.")
    points = R.relative_points(
        get_provider(),
        start,
        end,
        kin,
        latitude=latitude,
        longitude=longitude,
        house_system=astro.HOUSE_SYSTEM,
        node_mode=astro.NODE_MODE,
    )
    used = {r["key"] for r in session.relatives}
    key = next(f"k{i}" for i in itertools.count(1) if f"k{i}" not in used)
    entry = {**R.Relative(key, kin, points).to_dict(), "time_known": time_known}
    if person is not None:
        entry["person"] = str(person.public_id)
    session.relatives = [*session.relatives, entry]
    session.save(update_fields=["relatives", "updated_at"])


def remove_relative(session: Rectification, key: str) -> None:
    session.relatives = [r for r in session.relatives if r["key"] != key]
    session.save(update_fields=["relatives", "updated_at"])


def event_days(event: dict) -> tuple[date, date]:
    """First and last day the event may have been on (inclusive), from how precisely it is known."""
    year, month, day = event["year"], event.get("month"), event.get("day")
    if day:
        first = last = date(year, month, day)
    elif month:
        first = date(year, month, 1)
        last = (date(year + (month == 12), month % 12 + 1, 1)) - timedelta(days=1)
    else:
        first, last = date(year, 1, 1), date(year, 12, 31)
    return first, last


def event_window(person: Person, event: dict) -> tuple[datetime, datetime]:
    """The event's days as a UTC range, in the person's own time zone."""
    first, last = event_days(event)
    zone = (person.tz_name, float(person.longitude), person.tz_override_minutes)
    return (
        R.local_instant(first, time(0), *zone),
        R.local_instant(last + timedelta(days=1), time(0), *zone),
    )


def add_event(
    session: Rectification, kind: R.EventKind | str, year: int, month: int | None, day: int | None
) -> None:
    if len(session.events) >= MAX_EVENTS:
        raise ValueError("Too many events.")
    used = {e["key"] for e in session.events}
    key = next(f"e{i}" for i in itertools.count(1) if f"e{i}" not in used)
    entry = {
        "key": key,
        "kind": R.EventKind(kind).value,
        "year": year,
        "month": month,
        "day": day if month else None,
    }
    session.events = [*session.events, entry]
    session.save(update_fields=["events", "updated_at"])


def remove_event(session: Rectification, key: str) -> None:
    session.events = [e for e in session.events if e["key"] != key]
    session.save(update_fields=["events", "updated_at"])


def answer(session: Rectification, question_key: str, option_key: str) -> None:
    question = R.BANK_BY_KEY[question_key]
    if option_key != R.SKIP:
        question.option(option_key)
    if any(a["question"] == question_key for a in session.answers):
        return  # a double submit
    session.answers = [*session.answers, {"question": question_key, "option": option_key}]
    session.save(update_fields=["answers", "updated_at"])


def true_sign(person: Person) -> str:
    provider = get_provider()
    houses = compute_houses(
        provider,
        provider.to_tt(person.birth_utc),
        float(person.latitude),
        float(person.longitude),
        astro.HOUSE_SYSTEM,
    )
    return sign_of(houses.asc)


def finish(session: Rectification, ws: Workspace, reason: str) -> None:
    report = ws.report()
    session.report = report
    session.status = RectificationStatus.DONE
    session.stop_reason = reason
    session.engine_version = R.RECTIFICATION_VERSION
    session.predicted_sign = report["signs"][0]["sign"]
    fields = ["report", "status", "stop_reason", "engine_version", "predicted_sign", "updated_at"]
    if session.calibration:
        actual = true_sign(session.person)
        ranked = [item["sign"] for item in report["signs"]]
        shares = {item["sign"]: item["p"] for item in report["signs"]}
        session.true_sign = actual
        session.true_share = shares.get(actual, 0.0)
        session.true_rank = ranked.index(actual) + 1 if actual in ranked else None
        fields += ["true_sign", "true_share", "true_rank"]
    session.save(update_fields=fields)


def resume(session: Rectification) -> None:
    """Back to the questions after an early look at the result."""
    session.status = RectificationStatus.QUESTIONS
    session.stop_reason = ""
    session.save(update_fields=["status", "stop_reason", "updated_at"])


# --- reading the result ---------------------------------------------------------------


def local_zone(person: Person):
    if person.tz_override_minutes is not None:
        return timezone(timedelta(minutes=person.tz_override_minutes))
    return ZoneInfo(person.tz_name)


@dataclass(frozen=True)
class Range:
    start: datetime  # local
    end: datetime  # local
    p: float


def ranges(session: Rectification, report: dict) -> tuple[list[Range], bool]:
    """The report's likeliest time ranges in local time, and whether they say anything yet.

    They say nothing while they still cover most of the window (no evidence yet, or
    evidence that points nowhere in particular).
    """
    zone = local_zone(session.person)
    items = [
        Range(
            datetime.fromisoformat(r["start"]).astimezone(zone),
            datetime.fromisoformat(r["end"]).astimezone(zone),
            r["p"],
        )
        for r in report.get("ranges", [])
    ]
    covered = sum((r.end - r.start).total_seconds() for r in items)
    start, end = window_for(session, day_for(session.person))
    informative = bool(items) and covered < RANGES_INFORMATIVE_SHARE * (end - start).total_seconds()
    return items, informative


def suggested_time(ws: Workspace) -> tuple[datetime, int]:
    """Centre (UTC) and half-width (minutes) of the likeliest range, for setting the birth time."""
    posterior = ws.posterior
    candidates = posterior.credible_ranges()
    best = max(candidates, key=lambda r: r.p)
    length = (best.end - best.start).total_seconds() / 60
    if length > APPLY_MAX_RANGE_MINUTES:
        raise NotReady("The likeliest range is too long.")
    times = ws.grid.times_utc
    inside = [i for i, t in enumerate(times) if best.start <= t <= best.end]
    weights = posterior.probs[inside]
    cumulative = np.cumsum(weights) / weights.sum()
    centre = times[inside[int(np.searchsorted(cumulative, 0.5))]]
    reach = max((centre - best.start).total_seconds(), (best.end - centre).total_seconds()) / 60
    # The smallest window the birth-data form offers that still covers the range.
    half = next((w for w in WINDOW_CHOICES if w >= reach), None)
    if half is None:
        raise NotReady("The likeliest range is too long.")
    return centre, half


def _birth_data(person: Person, local_time, window: int, fold: int | None) -> BirthData:
    return BirthData(
        name=person.name,
        birth_date=person.birth_date,
        birth_time=local_time,
        place_label=person.place_label,
        latitude=person.latitude,
        longitude=person.longitude,
        tz_name=person.tz_name,
        country_code=person.country_code,
        city_id=person.city_id,
        time_accuracy=TimeAccuracy.APPROX,
        time_window_minutes=window,
        tz_override_minutes=person.tz_override_minutes,
        fold=fold,
        gender=person.gender,
        is_self=person.is_self,
    )


def apply(request, session: Rectification) -> Chart:
    """Set the person's birth time to the likeliest window and open their natal chart."""
    if session.calibration or session.status != RectificationStatus.DONE:
        raise NotReady("Only a finished, non-calibration session can set a birth time.")
    ws = workspace(session)
    centre, half = suggested_time(ws)
    person = session.person
    local = centre.astimezone(local_zone(person))
    data = _birth_data(person, local.time().replace(second=0, microsecond=0), half, None)
    try:
        resolution = data.resolve()
    except AmbiguousTimeError:
        data = _birth_data(person, data.birth_time, half, 0)
        resolution = data.resolve()
    except NonexistentTimeError as exc:
        data = _birth_data(person, exc.suggestion.time(), half, None)
        resolution = data.resolve()
    enforce(request, "person.edit")
    update_person(request, person, data, resolution)
    chart = astro.open_transits(request, PersonEntry(saved=person))
    session.applied_at = dj_timezone.now()
    session.save(update_fields=["applied_at", "updated_at"])
    return chart


__all__ = [
    "MAX_ANCHORS",
    "NotReady",
    "Range",
    "RelativeLimit",
    "Workspace",
    "accept_proposals",
    "add_anchor",
    "add_event",
    "add_relative",
    "answer",
    "apply",
    "can_add_relative",
    "consent_ai",
    "discard_proposals",
    "event_days",
    "event_window",
    "finish",
    "get_session",
    "go",
    "ranges",
    "remove_anchor",
    "remove_event",
    "remove_relative",
    "resume",
    "start",
    "workspace",
]

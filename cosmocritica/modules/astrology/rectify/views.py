"""Pages of the rising-sign finder.

``/astroloji/yukselen-bul/`` starts a session; ``/astroloji/yukselen-bul/<uuid>/`` shows
the session's current step (story, family, events, question or result) and takes every step's POST
(``action=…``), then redirects back to itself (works without JavaScript).
"""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone as dj_timezone
from django.views.decorators.http import require_http_methods

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.astro.sun_events import Prayer
from cosmocritica.charts.forms import TIME_WINDOWS
from cosmocritica.charts.models import Person
from cosmocritica.core.policy import PolicyDenied, denied_response, enforce

from ..engine import rectification as R
from ..labels import SIGNS
from ..models import Rectification, RectificationStatus
from . import ai, services
from . import texts as T
from .forms import AIConsentForm, AnchorForm, AnswerForm, EventForm, RelativeForm, StartForm, StoryForm

START_TEMPLATE = "astrology/rectify/start.html"
STORY_TEMPLATE = "astrology/rectify/story.html"
FAMILY_TEMPLATE = "astrology/rectify/family.html"
EVENTS_TEMPLATE = "astrology/rectify/events.html"
QUESTION_TEMPLATE = "astrology/rectify/question.html"
RESULT_TEMPLATE = "astrology/rectify/result.html"
#: Factors whose effect on the leader-versus-runner-up odds is smaller than this go unmentioned.
MIN_FACTOR_LOG_ODDS = 0.1


def session_url(session: Rectification) -> str:
    return reverse("astrology:rectify", kwargs={"public_id": session.public_id})


def _log_invalid(request, step: str, forms) -> None:
    bot = next((f.bot_reason for f in forms if getattr(f, "bot_reason", None)), None)
    fields = sorted({name for f in forms for name in f.errors})
    # Field names only: the values are personal data and never go into the log.
    log_event(
        request,
        EventType.FORM_INVALID,
        object_type=f"astrology.rectify.{step}",
        metadata={"fields": fields, **({"bot": bot} if bot else {})},
        meaningful=False,
    )
    request.activity_logged = True


@require_http_methods(["GET", "POST"])
def start(request):
    people = list(Person.objects.owned_by(request).order_by("name", "birth_date")[:200])
    form = StartForm(request.POST or None, people=people)
    context = {"form": form}
    if request.method != "POST":
        return render(request, START_TEMPLATE, context)
    if not form.is_valid():
        _log_invalid(request, "start", [form])
        return render(request, START_TEMPLATE, context, status=422)
    try:
        session = services.start(request, form.entry(), date_uncertain=form.cleaned_data["date_uncertain"])
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    return redirect(session_url(session))


# --- one session ----------------------------------------------------------------------


@require_http_methods(["GET", "POST"])
def session(request, public_id):
    item = services.get_session(request, public_id)
    if request.method == "POST":
        try:
            enforce(request, "rectify.step")
        except PolicyDenied as exc:
            return denied_response(request, exc.decision)
        return _post(request, item)
    if item.status == RectificationStatus.STORY:
        return _story(request, item, AnchorForm())
    if item.status == RectificationStatus.FAMILY:
        return _family(request, item, _relative_form(request, item))
    if item.status == RectificationStatus.EVENTS:
        return _events(request, item, _event_form(item))
    if item.status == RectificationStatus.QUESTIONS:
        ws = services.workspace(item)
        pick = ws.pick()
        if pick.question is None:
            services.finish(item, ws, pick.stop or "exhausted")
            return _result(request, item)
        return _question(request, item, ws, AnswerForm(question=pick.question))
    return _result(request, item)


def _post(request, item: Rectification):
    action = request.POST.get("action", "")
    status = item.status
    if action == "add_anchor" and status == RectificationStatus.STORY:
        form = AnchorForm(request.POST)
        if len(item.anchors) >= services.MAX_ANCHORS:
            form.add_error(None, f"En fazla {services.MAX_ANCHORS} bilgi ekleyebilirsin.")
        elif form.is_valid():
            try:
                services.add_anchor(item, form.cleaned_data["anchor"])
                return redirect(session_url(item))
            except R.UnavailableMarkError:
                form.add_error(
                    "mark", "Bu yerde o gün bu vakit oluşmuyor (yüksek enlem); başka bir vakit seçin."
                )
        _log_invalid(request, "story", [form])
        return _story(request, item, form, status=422)
    if action == "read_story" and status == RectificationStatus.STORY:
        return _read_story(request, item)
    if action == "explain" and status == RectificationStatus.DONE:
        return _explain(request, item)
    if action == "add_relative" and status == RectificationStatus.FAMILY:
        form = _relative_form(request, item, request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            try:
                services.add_relative(
                    item,
                    cd["kin"],
                    person=cd.get("person"),
                    birth_date=cd.get("birth_date"),
                    birth_time=cd.get("birth_time"),
                )
                return redirect(session_url(item))
            except services.RelativeLimit:
                form.add_error("kin", "Bu yakınlık için daha fazla kişi eklenemiyor.")
        _log_invalid(request, "family", [form])
        return _family(request, item, form, status=422)
    if action == "add_event" and status == RectificationStatus.EVENTS:
        form = _event_form(item, request.POST)
        if len(item.events) >= services.MAX_EVENTS:
            form.add_error(None, f"En fazla {services.MAX_EVENTS} olay ekleyebilirsin.")
        elif form.is_valid():
            cd = form.cleaned_data
            services.add_event(item, cd["kind"], cd["year"], cd.get("month"), cd.get("day"))
            return redirect(session_url(item))
        _log_invalid(request, "events", [form])
        return _events(request, item, form, status=422)
    if action == "remove_anchor" and status == RectificationStatus.STORY:
        services.remove_anchor(item, request.POST.get("key", ""))
    elif action == "accept_proposals" and status == RectificationStatus.STORY:
        services.accept_proposals(item, request.POST.getlist("pick"))
    elif action == "discard_proposals" and status == RectificationStatus.STORY:
        services.discard_proposals(item)
    elif action == "to_family" and status == RectificationStatus.STORY:
        services.go(item, RectificationStatus.FAMILY)
    elif action == "remove_relative" and status == RectificationStatus.FAMILY:
        services.remove_relative(item, request.POST.get("key", ""))
    elif action == "back_to_story" and status == RectificationStatus.FAMILY:
        services.go(item, RectificationStatus.STORY)
    elif action == "to_events" and status == RectificationStatus.FAMILY:
        services.go(item, RectificationStatus.EVENTS)
    elif action == "remove_event" and status == RectificationStatus.EVENTS:
        services.remove_event(item, request.POST.get("key", ""))
    elif action == "back_to_family" and status == RectificationStatus.EVENTS:
        services.go(item, RectificationStatus.FAMILY)
    elif action == "to_questions" and status == RectificationStatus.EVENTS:
        services.go(item, RectificationStatus.QUESTIONS)
    elif action == "back_to_events" and status == RectificationStatus.QUESTIONS:
        services.go(item, RectificationStatus.EVENTS)
    elif action == "answer" and status == RectificationStatus.QUESTIONS:
        question = R.BANK_BY_KEY.get(request.POST.get("question", ""))
        if question is not None:
            form = AnswerForm(request.POST, question=question)
            if not form.is_valid():
                ws = services.workspace(item)
                return _question(request, item, ws, form, status=422)
            services.answer(item, question.key, form.cleaned_data["option"])
    elif action == "finish" and status == RectificationStatus.QUESTIONS:
        services.finish(item, services.workspace(item), "early")
    elif action == "resume" and status == RectificationStatus.DONE and item.stop_reason == "early":
        services.resume(item)
    elif action == "apply" and status == RectificationStatus.DONE:
        try:
            chart = services.apply(request, item)
        except PolicyDenied as exc:
            return denied_response(request, exc.decision)
        except services.NotReady:
            return redirect(session_url(item))
        return redirect(chart)
    return redirect(session_url(item))


# --- the Claude layer -----------------------------------------------------------------


def _story_form(item: Rectification, data=None) -> StoryForm:
    return StoryForm(
        data,
        consented=item.ai_consent_at is not None,
        max_chars=settings.COSMO_RECTIFY_AI["max_story_chars"],
    )


def _ai_guard(request, item: Rectification) -> str | None:
    """Why a Claude call cannot run now (a message for the person), or None; takes the lock."""
    if ai.cap_reached():
        return "Bugünkü yapay zekâ kotası doldu. Yarın yeniden deneyebilirsin."
    if not ai.lock(item):
        return "Claude şu an bu oturum için çalışıyor; birkaç saniye sonra sayfayı yenile."
    return None


def _read_story(request, item: Rectification):
    if not ai.can_use(request):
        raise Http404
    form = _story_form(item, request.POST)
    if not form.is_valid():
        _log_invalid(request, "story_ai", [form])
        return _story(request, item, AnchorForm(), story_form=form, status=422)
    if len(item.anchors) >= services.MAX_ANCHORS:
        form.add_error(None, f"En fazla {services.MAX_ANCHORS} bilgi ekleyebilirsin.")
        return _story(request, item, AnchorForm(), story_form=form, status=422)
    if ai.story_reads_left(item) == 0:
        form.add_error(
            None, "Bu oturumda hikâye okuma hakkın doldu; bilgileri aşağıdan kendin ekleyebilirsin."
        )
        return _story(request, item, AnchorForm(), story_form=form, status=429)
    try:
        enforce(request, "rectify.ai")
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    if problem := _ai_guard(request, item):
        form.add_error(None, problem)
        return _story(request, item, AnchorForm(), story_form=form, status=503)
    try:
        if item.ai_consent_at is None:
            services.consent_ai(request, item)
        ai.count_one()
        reading = ai.read_story(item, form.cleaned_data["story"], services.day_for(item.person))
    except ai.AIError as exc:
        form.add_error(None, str(exc))
        return _story(request, item, AnchorForm(), story_form=form, status=503)
    finally:
        ai.unlock(item)
    if not reading.proposals:
        messages.info(
            request,
            "Claude hikâyende hesaba katılabilecek yeni bir saat bilgisi bulamadı. "
            "Aklına gelen bir ayrıntıyı ekleyip yeniden deneyebilir ya da aşağıdan kendin seçebilirsin.",
        )
    return redirect(session_url(item))


def _explain(request, item: Rectification):
    if not ai.can_use(request):
        raise Http404
    if ai.saved_explanation(item):
        return redirect(session_url(item))
    form = AIConsentForm(request.POST, consented=item.ai_consent_at is not None)
    if not form.is_valid():
        messages.error(request, form.errors["ai_consent"][0])
        return redirect(session_url(item))
    try:
        enforce(request, "rectify.ai")
    except PolicyDenied as exc:
        return denied_response(request, exc.decision)
    if problem := _ai_guard(request, item):
        messages.error(request, problem)
        return redirect(session_url(item))
    try:
        if item.ai_consent_at is None:
            services.consent_ai(request, item)
        ai.count_one()
        ranges, informative = services.ranges(item, item.report)
        ai.write_explanation(item, ranges, informative)
    except ai.AIError as exc:
        messages.error(request, str(exc))
    finally:
        ai.unlock(item)
    return redirect(session_url(item))


def _ai_base(request, item: Rectification) -> dict:
    usable = ai.can_use(request)
    return {
        "usable": usable,
        "consented": item.ai_consent_at is not None,
        "document": ai.consent_document() if usable else None,
        "cap_reached": usable and ai.cap_reached(),
    }


def _proposal_rows(item: Rectification) -> list[dict]:
    return [
        {
            "key": p["key"],
            "sentence": T.anchor_sentence(p["anchor"]),
            "note": T.anchor_note(p["anchor"]),
            "quote": p.get("quote", ""),
        }
        for p in item.ai.get("proposals", [])
    ]


# --- page contexts --------------------------------------------------------------------


def _base(item: Rectification) -> dict:
    person = item.person
    return {
        "session": item,
        "person": person,
        "action_url": session_url(item),
        "max_anchors": services.MAX_ANCHORS,
        "max_questions": R.MAX_QUESTIONS,
    }


def _sign_rows(shares: dict[str, float] | list[dict]) -> list[dict]:
    items = shares.items() if isinstance(shares, dict) else ((s["sign"], s["p"]) for s in shares)
    return [
        {"key": key, "label": SIGNS[key].label, "symbol": SIGNS[key].symbol, "pct": round(p * 100)}
        for key, p in items
    ]


def _day_marks(item: Rectification) -> list[dict]:
    day = services.day_for(item.person)
    zone = services.local_zone(item.person)
    names = {
        Prayer.IMSAK: "İmsak",
        Prayer.GUNES: "Güneş",
        Prayer.OGLE: "Öğle",
        Prayer.IKINDI: "İkindi",
        Prayer.AKSAM: "Akşam",
        Prayer.YATSI: "Yatsı",
    }
    return [
        {"label": label, "time": day.prayers[p].astimezone(zone).strftime("%H:%M")}
        for p, label in names.items()
        if day.prayers[p] is not None
    ]


def _story(
    request, item: Rectification, form: AnchorForm, *, story_form: StoryForm | None = None, status: int = 200
):
    accepted = set(item.ai.get("accepted", []))
    anchors = [
        {
            "key": a["key"],
            "sentence": T.anchor_sentence(a),
            "note": T.anchor_note(a),
            "from_ai": a["key"] in accepted,
        }
        for a in item.anchors
    ]
    can_add = len(item.anchors) < services.MAX_ANCHORS
    claude = _ai_base(request, item)
    proposals = _proposal_rows(item)
    claude |= {
        "proposals": proposals,
        "notes": item.ai.get("notes", []),
        "show_form": claude["usable"] and can_add and not proposals,
        "form": story_form or _story_form(item),
        "reads_left": ai.story_reads_left(item),
    }
    context = {
        **_base(item),
        "form": form,
        "anchors": anchors,
        "can_add": can_add,
        "day_marks": _day_marks(item),
        "claude": claude,
    }
    return render(request, STORY_TEMPLATE, context, status=status)


def _other_people(request, item: Rectification) -> list[Person]:
    """The owner's saved people other than the session's own, for picking a relative."""
    people = Person.objects.owned_by(request).exclude(pk=item.person_id)
    return list(people.order_by("name", "birth_date")[:200])


def _relative_form(request, item: Rectification, data=None) -> RelativeForm:
    return RelativeForm(data, people=_other_people(request, item), own_birth_date=item.person.birth_date)


def _relative_rows(item: Rectification, names: dict[str, str]) -> list[dict]:
    labels = {key: term.label for key, term in SIGNS.items()}
    rows = []
    for relative in item.relatives:
        title = str(T.KIN_YOURS[relative["kin"]])
        if relative.get("person") in names:
            title = f"{title} · {names[relative['person']]}"
        rows.append(
            {
                "key": relative["key"],
                "title": title,
                "points": ", ".join(T.point_text(point, labels) for point in relative["points"]),
                "note": T.relative_note(relative),
            }
        )
    return rows


def _family(request, item: Rectification, form: RelativeForm, status: int = 200):
    names = {str(p.public_id): p.name for p in form.people}
    context = {
        **_base(item),
        "form": form,
        "relatives": _relative_rows(item, names),
        "can_add": len(item.relatives) < services.MAX_RELATIVES,
        "max_relatives": services.MAX_RELATIVES,
    }
    return render(request, FAMILY_TEMPLATE, context, status=status)


def _event_form(item: Rectification, data=None) -> EventForm:
    return EventForm(data, own_birth_date=item.person.birth_date, today=dj_timezone.localdate())


def _events(request, item: Rectification, form: EventForm, status: int = 200):
    context = {
        **_base(item),
        "form": form,
        "events": [{"key": e["key"], "title": T.event_title(e)} for e in item.events],
        "can_add": len(item.events) < services.MAX_EVENTS,
        "max_events": services.MAX_EVENTS,
    }
    return render(request, EVENTS_TEMPLATE, context, status=status)


def _question(request, item: Rectification, ws: services.Workspace, form: AnswerForm, status: int = 200):
    wording = T.QUESTIONS[form.question.key]
    context = {
        **_base(item),
        "form": form,
        "question": form.question,
        "wording": wording,
        "number": len(item.answers) + 1,
        "leaders": _sign_rows(dict(list(ws.posterior.sign_shares().items())[:3])),
    }
    return render(request, QUESTION_TEMPLATE, context, status=status)


def _reason(entry: dict, favoured: str, item: Rectification) -> str | None:
    """One sentence: this piece of evidence worked for the ``favoured`` sign (a key)."""
    meta, label = entry["meta"], SIGNS[favoured].label
    if entry["kind"] == "anchor":
        anchors = {a["key"]: a for a in item.anchors}
        anchor = anchors.get(meta["anchor"]["key"]) or meta["anchor"]
        return f"“{T.anchor_sentence(anchor)}” bilgisi {label} lehine çalıştı."
    if entry["kind"] == "question" and meta.get("question") in T.QUESTIONS:
        return f"{T.answer_sentence(meta['question'], meta['option'])} {label} lehine çalıştı."
    if entry["kind"] == "family":
        key = entry["key"].removeprefix("family:")
        relative = next((r for r in item.relatives if r["key"] == key), None)
        if relative is None:
            return None
        hit = next((h for h in meta["hits"] if favoured in h["signs"]), None)
        if hit is not None:
            return f"{T.capitalize(T.echo_sentence(relative, hit, label))}; bu {label} lehine çalıştı."
        return f"{T.relative_source(relative)} {label} lehine çalıştı."
    if entry["kind"] == "event":
        key = entry["key"].removeprefix("event:")
        event = next((e for e in item.events if e["key"] == key), None)
        if event is None:
            return None
        hit = next((h for h in meta["hits"] if favoured in h["signs"]), None)
        if hit is not None:
            return f"{T.event_sentence(event, hit, label)}; bu {label} lehine çalıştı."
        return f"{T.event_source(event)} {label} lehine çalıştı."
    return None


def explanation(item: Rectification) -> list[str]:
    """Plain sentences from the report's numbers: what moved the leader ahead of the runner-up."""
    report = item.report
    lines = [
        "Başlangıçta her burcun payı, doğduğun gün doğu ufkunda kaldığı süreye göre belirlendi: "
        "bazı burçlar iki buçuk saat, bazıları bir saat kadar yükselir."
    ]
    if not report.get("evidence"):
        lines.append("Henüz bir bilgi vermediğin için oranlar yalnızca bu sürelerden geliyor.")
        return lines
    contrast = report.get("contrast")
    if not contrast:
        return lines
    leader, runner = contrast["leader"], contrast["runner_up"]
    evidence = {e["key"]: e for e in report["evidence"]}
    reasons = []
    for factor in contrast["factors"]:
        if abs(factor["log_odds"]) < MIN_FACTOR_LOG_ODDS or len(reasons) == 4:
            break
        reason = _reason(evidence[factor["key"]], leader if factor["log_odds"] > 0 else runner, item)
        if reason is not None:
            reasons.append(reason)
    pair = f"{SIGNS[leader].label} ile {SIGNS[runner].label}"
    if not reasons:
        lines.append(
            f"Verdiğin bilgiler {pair} arasında belirgin bir fark yaratmadı; "
            "aradaki fark çoğunlukla başlangıç paylarından geliyor."
        )
        return lines
    lines.append(f"{pair} arasındaki farkı en çok şunlar yarattı:")
    return lines + reasons


def _result(request, item: Rectification):
    report = item.report
    ranges, informative = services.ranges(item, report)
    suggestion = None
    if informative and not item.calibration:
        try:
            centre, half = services.suggested_time(services.workspace(item))
            suggestion = {
                "time": centre.astimezone(services.local_zone(item.person)).strftime("%H:%M"),
                "window": dict(TIME_WINDOWS)[half],
            }
        except services.NotReady:
            suggestion = None
    answers = [
        {
            "title": T.QUESTIONS[a["question"]]["title"],
            "answer": T.SKIP_LABEL
            if a["option"] == R.SKIP
            else T.QUESTIONS[a["question"]]["options"][a["option"]],
        }
        for a in item.answers
        if a["question"] in T.QUESTIONS
    ]
    calibration = None
    if item.calibration and item.true_sign:
        calibration = {
            "true": SIGNS[item.true_sign].label,
            "pct": round((item.true_share or 0) * 100),
            "rank": item.true_rank,
            "hit": item.true_rank == 1,
        }
    claude = _ai_base(request, item)
    saved = ai.saved_explanation(item)
    claude |= {
        "paragraphs": ai.paragraphs(saved["text"]) if saved else [],
        "show_form": claude["usable"] and saved is None,
    }
    context = {
        **_base(item),
        "claude": claude,
        "signs": _sign_rows(report.get("signs", [])),
        "ranges": ranges,
        "informative": informative,
        "explanation": explanation(item),
        "stop_text": T.STOP_REASONS.get(item.stop_reason, ""),
        "can_resume": item.stop_reason == "early",
        "suggestion": suggestion,
        "anchors": [T.anchor_sentence(a) for a in item.anchors],
        "events": [T.event_title(e) for e in item.events],
        "relatives": _relative_rows(item, {str(p.public_id): p.name for p in _other_people(request, item)}),
        "answers": answers,
        "calibration": calibration,
    }
    return render(request, RESULT_TEMPLATE, context)

"""Claude in the rising-sign finder: a birth story read into anchors, a result explained.

The engine computes every figure. Claude does two things here, each only when the person
asks for it and after they turned the layer on for the session (legal: ``ai_rectify``):

- :func:`read_story` turns a free-text birth story into *proposed* anchors. They are checked
  by the engine (each must exist on that day at that place) and wait in ``session.ai`` until
  the person accepts them one by one; the story text itself is not stored.
- :func:`write_explanation` writes a short "why this sign" text from the result's report.

What leaves the site: the story text; for an explanation the sign shares, the time ranges,
the birth-story sentences, the questions and the answers given. Never a name, birth date,
place, account or visitor id, a relative's data or a life event's kind or date (those are
named only as "family" and "life event" with their effect).

Who may use it: ``COSMO_RECTIFY_AI["audience"]`` "staff" (the owner and accounts given
``astrology.use_rectify_ai``) or "public". Cost guards: a lock per session, the
``rectify.ai`` rate limit, a site-wide daily cap, story readings per session, and one
explanation per result.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from dataclasses import dataclass, field
from functools import cache

import anthropic
from django.conf import settings
from django.core.cache import cache as django_cache
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from cosmocritica.legal.models import DocumentKind
from cosmocritica.legal.services import current_document

from ..engine import rectification as R
from ..labels import SIGNS
from ..models import Rectification
from . import prompts
from . import texts as T
from .services import MAX_ANCHORS

logger = logging.getLogger(__name__)

#: Server-side retry on another model when the requested one declines (stop_reason "refusal").
FALLBACK_BETA = "server-side-fallback-2026-07-01"
#: Longer than one call with its retries (timeout × 3), so a slow answer keeps its lock.
LOCK_SECONDS = 200
DAY_SECONDS = 26 * 60 * 60
MAX_QUOTE_CHARS = 160
#: Factors of the leader-versus-runner-up odds shown to Claude: at most this many, none weaker.
MAX_FACTORS = 6
MIN_LOG_ODDS = 0.05
MAX_NOTE_CHARS = 240
_CLOCK = re.compile(r"^([01]?\d|2[0-3])[:.]([0-5]\d)$")

FAILED = _(
    "Şu an Claude’a ulaşılamadı. Biraz sonra yeniden deneyebilir ya da bilgiyi aşağıdan kendin ekleyebilirsin."
)
BUSY = _("Yapay zekâ servisi şu an yoğun. Lütfen birkaç dakika sonra yeniden dene.")
REFUSED = _("Claude bu metni işlemedi. Hikâyeyi farklı sözlerle yazmayı deneyebilirsin.")
EXPLAIN_FAILED = _("Şu an açıklama yazılamadı. Biraz sonra yeniden deneyebilirsin.")


class AIError(Exception):
    """A call that produced nothing usable; ``str(exc)`` is the message for the person."""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    attempts: int = 0

    @classmethod
    def of(cls, usage) -> Usage:
        """Tokens of every attempt (a fallback bills both)."""
        attempts = list(getattr(usage, "iterations", None) or []) or [usage]
        names = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        totals = {name: sum(getattr(a, name, 0) or 0 for a in attempts) for name in names}
        return cls(**totals, attempts=len(attempts))

    def cost(self) -> float:
        """Estimated USD, from ``COSMO_RECTIFY_AI["prices"]`` (per million tokens)."""
        prices = settings.COSMO_RECTIFY_AI["prices"]
        return (
            self.input_tokens * prices["input"]
            + self.output_tokens * prices["output"]
            + self.cache_creation_input_tokens * prices["cache_write"]
            + self.cache_read_input_tokens * prices["cache_read"]
        ) / 1_000_000


@dataclass
class StoryReading:
    proposals: list[dict] = field(default_factory=list)  # [{"key", "anchor", "quote"}]
    notes: list[str] = field(default_factory=list)


# --- availability and guards -------------------------------------------------------------


def consent_document():
    return current_document(DocumentKind.AI_RECTIFY)


def is_configured() -> bool:
    conf = settings.COSMO_RECTIFY_AI
    return bool(conf.get("enabled") and settings.ANTHROPIC_API_KEY and consent_document())


def can_use(request) -> bool:
    if not is_configured():
        return False
    if settings.COSMO_RECTIFY_AI.get("audience") == "public":
        return True
    user = request.user
    return bool(user.is_authenticated and user.is_active and user.has_perm("astrology.use_rectify_ai"))


def _day_key() -> str:
    return f"rectify:ai:day:{timezone.localdate():%Y%m%d}"


def used_today() -> int:
    return int(django_cache.get(_day_key()) or 0)


def cap_reached() -> bool:
    return used_today() >= settings.COSMO_RECTIFY_AI["daily_cap"]


def count_one() -> None:
    key = _day_key()
    django_cache.add(key, 0, timeout=DAY_SECONDS)
    try:
        django_cache.incr(key)
    except ValueError:  # expired between add and incr
        django_cache.set(key, 1, timeout=DAY_SECONDS)


def _lock_key(session: Rectification) -> str:
    return f"rectify:ai:lock:{session.pk}"


def lock(session: Rectification) -> bool:
    return django_cache.add(_lock_key(session), 1, timeout=LOCK_SECONDS)


def unlock(session: Rectification) -> None:
    django_cache.delete(_lock_key(session))


def story_reads_left(session: Rectification) -> int:
    return max(0, settings.COSMO_RECTIFY_AI["story_reads"] - session.ai.get("calls", {}).get("story", 0))


# --- the request -------------------------------------------------------------------------


@cache
def _client(api_key: str, timeout: float) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=2)


def get_client() -> anthropic.Anthropic:
    return _client(settings.ANTHROPIC_API_KEY, float(settings.COSMO_RECTIFY_AI["timeout"]))


def request_args(system: str, prompt: str, schema: dict | None = None) -> dict:
    conf = settings.COSMO_RECTIFY_AI
    output_config: dict = {"effort": conf["effort"]}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    args = {
        "model": conf["model"],
        "max_tokens": conf["max_tokens"],
        "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": prompt}],
        "output_config": output_config,
    }
    if conf.get("fallbacks"):
        args |= {"betas": [FALLBACK_BETA], "fallbacks": "default"}
    return args


def _call(args: dict, what: str, failed) -> tuple[str, str, Usage]:
    """One request: the answer's text, the model that wrote it, and the tokens it took."""
    try:
        message = get_client().beta.messages.create(**args)
    except anthropic.RateLimitError:
        logger.warning("Rectify AI (%s): rate limited by the API", what)
        raise AIError(str(BUSY)) from None
    except anthropic.APIStatusError as exc:
        logger.error(
            "Rectify AI (%s): API error %s (request %s)",
            what,
            exc.status_code,
            getattr(exc, "request_id", None),
        )
        raise AIError(str(failed)) from None
    except anthropic.APIConnectionError:
        logger.warning("Rectify AI (%s): connection error or timeout", what)
        raise AIError(str(failed)) from None
    usage = Usage.of(message.usage)
    if message.stop_reason != "end_turn":
        category = getattr(message.stop_details, "category", None) if message.stop_details else None
        logger.warning("Rectify AI (%s): stop_reason=%s category=%s", what, message.stop_reason, category)
        raise AIError(str(REFUSED if message.stop_reason == "refusal" else failed))
    # With a mid-answer fallback the second model continues the first one's text: join as is.
    text = "".join(block.text for block in message.content if block.type == "text").strip()
    logger.info(
        "Rectify AI (%s): model=%s input=%s output=%s attempts=%s",
        what,
        message.model,
        usage.input_tokens,
        usage.output_tokens,
        usage.attempts,
    )
    return text, message.model or "", usage


def _record(session: Rectification, call: str, model: str, usage: Usage, **changes) -> None:
    """Add one call's tokens and cost to the session, together with ``changes`` to ``session.ai``."""
    with transaction.atomic():
        row = Rectification.objects.select_for_update().get(pk=session.pk)
        data = dict(row.ai)
        calls = dict(data.get("calls", {}))
        calls[call] = calls.get(call, 0) + 1
        totals = dict(data.get("usage", {}))
        for name in (
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        ):
            totals[name] = totals.get(name, 0) + getattr(usage, name)
        totals["cost_usd"] = round(totals.get("cost_usd", 0.0) + usage.cost(), 6)
        data |= {"calls": calls, "usage": totals, "model": model, **changes}
        row.ai = data
        row.save(update_fields=["ai", "updated_at"])
    session.ai = row.ai


# --- reading a story ---------------------------------------------------------------------


def _clean_text(value, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _clock(value) -> str | None:
    match = _CLOCK.match(str(value or "").strip())
    return f"{int(match.group(1)):02d}:{match.group(2)}" if match else None


def anchor_from(item: dict) -> R.Anchor | None:
    """The engine's anchor for one proposal, keeping only the fields its relation uses."""
    try:
        relation = R.Relation(item.get("relation"))
        moment = R.Moment(item.get("moment") or "birth")
        data: dict = {
            "key": "new",
            "relation": relation,
            "moment": moment,
            "teller": R.Teller(item.get("teller") or "family"),
        }
        if moment == R.Moment.NEWS:
            data["channel"] = R.Channel(item.get("channel") or "unknown")
        if relation == R.Relation.DURING:
            data["day_part"] = item.get("day_part")
        else:
            data["mark"] = item.get("mark")
            if data["mark"] == R.Mark.CLOCK:
                data["clock"] = _clock(item.get("clock"))
            if relation == R.Relation.BETWEEN:
                data["until"] = item.get("until")
                if data["until"] == R.Mark.CLOCK:
                    data["until_clock"] = _clock(item.get("until_clock"))
        return R.Anchor.from_dict(data)
    except (TypeError, ValueError):
        return None


def _same(anchor: R.Anchor) -> tuple:
    data = anchor.to_dict()
    data.pop("key", None)
    return tuple(sorted(data.items()))


def parse_story(raw: dict, session: Rectification, day: R.DayClock) -> StoryReading:
    """Keep the proposals the engine can use: valid, possible on that day, new, within the limit."""
    room = min(prompts.MAX_PROPOSALS, MAX_ANCHORS - len(session.anchors))
    seen = {_same(R.Anchor.from_dict(a)) for a in session.anchors}
    reading = StoryReading(
        notes=[_clean_text(n, MAX_NOTE_CHARS) for n in raw.get("notes") or [] if str(n).strip()][
            : prompts.MAX_NOTES
        ]
    )
    for item in raw.get("anchors") or []:
        if len(reading.proposals) >= room:
            break
        if not isinstance(item, dict):
            continue
        anchor = anchor_from(item)
        if anchor is None:
            continue
        try:
            anchor.windows(day)
        except R.UnavailableMarkError:
            continue
        if _same(anchor) in seen:
            continue
        seen.add(_same(anchor))
        key = f"p{len(reading.proposals) + 1}"
        reading.proposals.append(
            {
                "key": key,
                "anchor": {**anchor.to_dict(), "key": key},
                "quote": _clean_text(item.get("quote"), MAX_QUOTE_CHARS),
            }
        )
    return reading


def story_prompt(text: str) -> str:
    story = text.replace("<", "‹").replace(">", "›").strip()
    return f"<hikaye>\n{story}\n</hikaye>"


def read_story(session: Rectification, text: str, day: R.DayClock) -> StoryReading:
    """Ask Claude for anchors in ``text`` and keep the usable ones as proposals (raises AIError)."""
    args = request_args(prompts.STORY_SYSTEM, story_prompt(text), prompts.STORY_SCHEMA)
    answer, model, usage = _call(args, "story", FAILED)
    try:
        raw = json.loads(answer)
    except json.JSONDecodeError:
        logger.warning("Rectify AI (story): the answer was not JSON")
        _record(session, "story", model, usage)
        raise AIError(str(FAILED)) from None
    reading = parse_story(raw if isinstance(raw, dict) else {}, session, day)
    _record(
        session,
        "story",
        model,
        usage,
        proposals=reading.proposals,
        notes=reading.notes,
        story_chars=len(text),
    )
    return reading


# --- explaining a result -----------------------------------------------------------------


def report_digest(report: dict) -> str:
    return hashlib.sha256(json.dumps(report, sort_keys=True, default=str).encode()).hexdigest()[:16]


def saved_explanation(session: Rectification) -> dict | None:
    """The stored explanation, if it was written for the result shown now."""
    stored = session.ai.get("explanation")
    if stored and session.report and stored.get("report") == report_digest(session.report):
        return stored
    return None


def _strength(log_odds: float) -> str:
    """A factor as words and a rough multiple: the engine's exact ratio reads falsely precise."""
    ratio = math.exp(abs(log_odds))
    if ratio < 1.5:
        word = "hafif"
    elif ratio < 3:
        word = "belirgin"
    elif ratio < 10:
        word = "güçlü"
    else:
        return "çok güçlü, 10 kattan fazla"
    amount = f"{ratio:.1f}".replace(".", ",") if ratio < 2 else str(round(ratio))
    return f"{word}, yaklaşık {amount} kat"


def _anchor_text(anchor: dict) -> str:
    return f"Doğum hikâyesi: “{T.anchor_sentence(anchor)}” ({T.anchor_note(anchor)})"


def _answer_text(question: str, option: str) -> str:
    wording = T.QUESTIONS[question]
    text = f"Soru: {wording['title']} — “{wording.get('quote') or wording['text']}”"
    return f"{text} Cevabı: “{wording['options'][option]}”"


FAMILY_TEXT = "Aile: yakınlarından birinin doğum tarihi (ayrıntısı gönderilmedi)"
EVENT_TEXT = "Hayat olayı: eklediği olaylardan biri (ayrıntısı gönderilmedi)"


def _describe(entry: dict, session: Rectification) -> str | None:
    """One piece of evidence as Claude may see it: no family or life-event detail."""
    kind, meta = entry["kind"], entry["meta"]
    if kind == "anchor":
        anchors = {a["key"]: a for a in session.anchors}
        return _anchor_text(anchors.get(meta["anchor"]["key"]) or meta["anchor"])
    if kind == "question" and meta.get("question") in T.QUESTIONS:
        return _answer_text(meta["question"], meta["option"])
    if kind == "family":
        return FAMILY_TEXT
    if kind == "event":
        return EVENT_TEXT
    return None


def _given(session: Rectification) -> list[str]:
    """Everything the person told, as Claude may see it."""
    lines = [f"- {_anchor_text(a)}" for a in session.anchors]
    if session.relatives:
        lines.append(f"- Aile: {len(session.relatives)} yakınının doğum tarihi (ayrıntısı gönderilmedi)")
    if session.events:
        lines.append(f"- Hayat olayları: {len(session.events)} olay (ayrıntısı gönderilmedi)")
    lines += [
        f"- {_answer_text(a['question'], a['option'])}"
        for a in session.answers
        if a["option"] != R.SKIP and a["question"] in T.QUESTIONS
    ]
    skipped = sum(a["option"] == R.SKIP for a in session.answers)
    if skipped:
        lines.append(f"- {skipped} soruya “bilmiyorum” dedi.")
    return lines or ["- Hiçbir bilgi vermedi; oranlar yalnızca başlangıç paylarından geliyor."]


def explain_prompt(session: Rectification, ranges: list, informative: bool) -> str:
    """The result as plain text for Claude, from the stored session and report only."""
    report = session.report
    lines = ["<sonuc>", "En olası yükselenler:"]
    lines += [f"- {SIGNS[s['sign']].label}: %{round(s['p'] * 100)}" for s in report.get("signs", [])[:5]]
    lines += ["", "Kişinin verdiği bilgiler:", *_given(session)]
    contrast = report.get("contrast")
    evidence = {e["key"]: e for e in report.get("evidence", [])}
    if contrast:
        leader, runner = SIGNS[contrast["leader"]].label, SIGNS[contrast["runner_up"]].label
        lines += [
            "",
            f"Öne çıkan: {leader}. İkinci: {runner}.",
            f"{leader} ile {runner} arasındaki farkı yaratanlar:",
        ]
        listed = 0
        for factor in contrast["factors"]:
            entry = evidence.get(factor["key"])
            text = _describe(entry, session) if entry else None
            if text is None or abs(factor["log_odds"]) < MIN_LOG_ODDS:
                continue
            favoured = leader if factor["log_odds"] > 0 else runner
            lines.append(f"- {text} → {favoured} lehine ({_strength(factor['log_odds'])})")
            listed += 1
            if listed == MAX_FACTORS:
                break
        if not listed:
            lines.append(
                "- Verilen bilgilerin hiçbiri bu ikisi arasında belirgin bir fark yaratmadı; "
                "fark başlangıç paylarından geliyor."
            )
    if informative and ranges:
        spans = ", ".join(f"{r.start:%H:%M}–{r.end:%H:%M}" for r in ranges)
        lines += ["", f"En olası saat aralıkları (yerel saat, olasılığın en az %80'i): {spans}"]
    else:
        lines += ["", "Belirgin bir saat aralığı yok."]
    lines += [
        f"Nasıl bitti: {T.STOP_REASONS.get(session.stop_reason, '')}",
        f"Deneme modu: {'evet' if session.calibration else 'hayır'}",
        "</sonuc>",
    ]
    return "\n".join(lines)


def paragraphs(text: str) -> list[str]:
    return [part.strip() for part in text.split("\n\n") if part.strip()]


def write_explanation(session: Rectification, ranges: list, informative: bool) -> str:
    """Ask Claude to explain the stored result and keep the text with it (raises AIError)."""
    args = request_args(prompts.EXPLAIN_SYSTEM, explain_prompt(session, ranges, informative))
    text, model, usage = _call(args, "explain", EXPLAIN_FAILED)
    if not text:
        _record(session, "explain", model, usage)
        raise AIError(str(EXPLAIN_FAILED))
    record = {
        "text": text,
        "report": report_digest(session.report),
        "model": model,
        "created_at": timezone.now().isoformat(),
    }
    _record(session, "explain", model, usage, explanation=record)
    return text

"""The conversation loop: Claude answers, calls our tools, reads their results, answers again.

One typed message is one *turn*: the message, up to ``max_rounds`` rounds of (answer with
tool calls → tool results), then a final answer without tools. Each request and response is
stored as it happens and never edited afterwards (see ``models``). A turn is a generator of
:class:`Event` the view streams to the page: ``delta`` (a piece of text), ``tool`` (a tool
started or finished), ``reset`` (the round is asked again: drop its text), then ``done`` or
``error``.

What leaves the site: the typed messages, and the chart facts and site texts the tools return
for the asking account's own people or for birth data typed in the chat. Cost guards: one turn
at a time per conversation (a lock), a daily message cap per account, the round cap and
``max_tokens``. Settings: ``COSMO_ASSISTANT``.
"""

from __future__ import annotations

import logging
from collections.abc import Generator, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache

import anthropic
from django.conf import settings
from django.core.cache import cache as django_cache
from django.db.models import F, Max
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from . import tools
from .models import Conversation, Depth, Message, Role
from .prompts import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

#: Server-side retry on another model when the requested one declines (stop_reason "refusal").
FALLBACK_BETA = "server-side-fallback-2026-07-01"
#: With ``drop_block``, a history that no longer matches its thinking blocks (after a system
#: prompt change, say) goes on without them instead of failing.
BINDING_BETA = "thinking-binding-controls-2026-08-01"
#: Longer than the longest turn (rounds × a slow answer), so a running turn keeps its lock.
LOCK_SECONDS = 30 * 60
DAY_SECONDS = 26 * 60 * 60
#: Times a round is asked again after a tool input the SDK could not parse at all.
JSON_RETRIES = 2
#: Kept from an answer that came partly from a declined model: everything after the last
#: ``fallback`` block, and before it only these (the API's echo rule for fallback turns).
BEFORE_FALLBACK = frozenset({"text", "fallback"})

FAILED = _("Şu an yanıt oluşturulamadı. Biraz sonra yeniden deneyebilirsiniz.")
BUSY = _("Yapay zekâ servisi şu an yoğun. Lütfen birkaç dakika sonra yeniden deneyin.")
REFUSED = _("Model bu isteğe yanıt vermedi. Soruyu farklı biçimde sormayı deneyebilirsiniz.")
TOO_LONG = _("Yanıt uzunluk sınırına takıldı. Soruyu daraltıp yeniden deneyebilirsiniz.")


@dataclass(frozen=True)
class Event:
    kind: str
    data: dict = field(default_factory=dict)


# --- access and guards -----------------------------------------------------------------


def is_configured() -> bool:
    return bool(settings.COSMO_ASSISTANT.get("enabled") and settings.ANTHROPIC_API_KEY)


def can_use(user) -> bool:
    """The owner (superusers have every permission) and accounts given the permission."""
    return bool(user.is_authenticated and user.is_active and user.has_perm("assistant.use_assistant"))


def _day_key(user) -> str:
    return f"assistant:day:{user.pk}:{timezone.localdate():%Y%m%d}"


def used_today(user) -> int:
    return int(django_cache.get(_day_key(user)) or 0)


def cap_reached(user) -> bool:
    return used_today(user) >= settings.COSMO_ASSISTANT["daily_messages"]


def count_one(user) -> None:
    key = _day_key(user)
    django_cache.add(key, 0, timeout=DAY_SECONDS)
    try:
        django_cache.incr(key)
    except ValueError:  # expired between add and incr
        django_cache.set(key, 1, timeout=DAY_SECONDS)


def _lock_key(conversation: Conversation) -> str:
    return f"assistant:lock:{conversation.pk}"


def lock(conversation: Conversation) -> bool:
    return django_cache.add(_lock_key(conversation), 1, timeout=LOCK_SECONDS)


def unlock(conversation: Conversation) -> None:
    django_cache.delete(_lock_key(conversation))


# --- the request -----------------------------------------------------------------------


@cache
def _client(api_key: str, timeout: float) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=2)


def get_client() -> anthropic.Anthropic:
    return _client(settings.ANTHROPIC_API_KEY, float(settings.COSMO_ASSISTANT["timeout"]))


def prompt_content(text: str, note: str = "") -> list[dict]:
    """A typed message: today's date (the system prompt never changes) and any note first, then the text."""
    lines = [f"Şu an: {tools.now_text()} (Türkiye saati)", *([note] if note else [])]
    context = "<bağlam>" + "\n".join(lines) + "</bağlam>"
    return [{"type": "text", "text": context}, {"type": "text", "text": text}]


def history(conversation: Conversation) -> list[dict]:
    return [{"role": m.role, "content": m.content} for m in conversation.messages.order_by("seq")]


def model_choices() -> list[tuple[str, str]]:
    return [(model, conf["label"]) for model, conf in settings.COSMO_ASSISTANT["models"].items()]


def model_label(model: str) -> str:
    conf = settings.COSMO_ASSISTANT["models"].get(model)
    return conf["label"] if conf else model


def effort(conversation: Conversation) -> str:
    efforts = settings.COSMO_ASSISTANT["efforts"]
    return efforts.get(conversation.depth) or efforts[Depth.STANDARD]


def request_args(conversation: Conversation, messages: list[dict], *, final: bool = False) -> dict:
    conf = settings.COSMO_ASSISTANT
    args = {
        "model": conversation.model,
        "max_tokens": conf["max_tokens"],
        "system": [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        "tools": tools.definitions(),
        "messages": messages,
        # Opus 5.5 and Sonnet 5.5 always think adaptively; effort sets the depth.
        "thinking": {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}},
        "output_config": {"effort": effort(conversation)},
        # Moves a cache breakpoint to the end of each request: the history is read from cache.
        "cache_control": {"type": "ephemeral"},
        "betas": [BINDING_BETA],
    }
    if final:
        # The round cap is reached: answer from what the tools returned so far.
        args["tool_choice"] = {"type": "none"}
    if conf.get("fallbacks"):
        args["betas"] = [*args["betas"], FALLBACK_BETA]
        args["fallbacks"] = "default"
    return args


def echo_content(blocks) -> list[dict]:
    """The answer's blocks as they must go back in the next request."""
    dumped = [block.to_dict(mode="json") for block in blocks]
    boundary = max((i for i, b in enumerate(dumped) if b.get("type") == "fallback"), default=-1)
    return [b for i, b in enumerate(dumped) if i >= boundary or b.get("type") in BEFORE_FALLBACK]


def usage_dict(usage) -> dict:
    """Tokens of every attempt (a fallback bills both)."""
    attempts = list(getattr(usage, "iterations", None) or []) or [usage]
    names = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    totals = {name: sum(getattr(a, name, 0) or 0 for a in attempts) for name in names}
    return {**totals, "attempts": len(attempts)}


def cost(usage: dict, model: str) -> Decimal:
    """Estimated from the price table; a model no longer listed is priced as the preselected one."""
    models = settings.COSMO_ASSISTANT["models"]
    prices = (models.get(model) or models[settings.COSMO_ASSISTANT["model"]])["prices"]
    dollars = (
        usage["input_tokens"] * prices["input"]
        + usage["output_tokens"] * prices["output"]
        + usage["cache_creation_input_tokens"] * prices["cache_write"]
        + usage["cache_read_input_tokens"] * prices["cache_read"]
    ) / 1_000_000
    return Decimal(str(round(dollars, 4)))


# --- storage ---------------------------------------------------------------------------


def start(user, depth: str, model: str = "") -> Conversation:
    """Model and depth stay for the whole conversation: the history is cached and bound to the model."""
    conf = settings.COSMO_ASSISTANT
    return Conversation.objects.create(
        owner=user,
        model=model if model in conf["models"] else conf["model"],
        depth=depth if depth in Depth.values else Depth.STANDARD,
    )


def _append(conversation: Conversation, seq: int, role: str, content: list[dict], **fields) -> Message:
    now = timezone.now()
    message = Message.objects.create(
        conversation=conversation, seq=seq, role=role, content=content, created_at=now, **fields
    )
    Conversation.objects.filter(pk=conversation.pk).update(updated_at=now)
    return message


def _record_usage(conversation: Conversation, usage: dict) -> None:
    Conversation.objects.filter(pk=conversation.pk).update(
        input_tokens=F("input_tokens") + usage["input_tokens"],
        output_tokens=F("output_tokens") + usage["output_tokens"],
        cache_write_tokens=F("cache_write_tokens") + usage["cache_creation_input_tokens"],
        cache_read_tokens=F("cache_read_tokens") + usage["cache_read_input_tokens"],
        cost_usd=F("cost_usd") + cost(usage, conversation.model),
    )


def title_from(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= 80 else line[:79].rstrip() + "…"


# --- the turn --------------------------------------------------------------------------


def _stream(args: dict) -> Generator[Event, None, object]:
    """One request, its text streamed as ``delta`` events; returns the final message."""
    for attempt in range(JSON_RETRIES + 1):
        try:
            with get_client().beta.messages.stream(**args) as stream:
                for event in stream:
                    if event.type == "text":
                        yield Event("delta", {"text": event.text})
                return stream.get_final_message()
        except ValueError:
            # A tool input the SDK could not parse at all: there is no tool_use id to answer.
            if attempt == JSON_RETRIES:
                raise
            logger.warning("Assistant: unparseable tool input, asking again")
            yield Event("reset")
    raise AssertionError("unreachable")


def _run_tools(calls: list[dict], ctx: tools.Context) -> Generator[Event, None, list[dict]]:
    results = []
    for call in calls:
        about = {"id": call["id"], "name": call["name"], "label": tools.label(call["name"])}
        yield Event("tool", {**about, "state": "running"})
        output, is_error = tools.run(call["name"], call.get("input"), ctx)
        result = {"type": "tool_result", "tool_use_id": call["id"], "content": output}
        if is_error:
            result["is_error"] = True
        results.append(result)
        yield Event("tool", {**about, "state": "error" if is_error else "done"})
    return results


def run_turn(conversation: Conversation, text: str, user, note: str = "") -> Iterator[Event]:
    """Store the typed message, then talk to Claude until it answers. The caller holds the lock."""
    rounds = settings.COSMO_ASSISTANT["max_rounds"]
    seq = (conversation.messages.aggregate(last=Max("seq"))["last"] or 0) + 1
    _append(conversation, seq, Role.USER, prompt_content(text, note))
    seq += 1
    if not conversation.title:
        conversation.title = title_from(text)
        Conversation.objects.filter(pk=conversation.pk).update(title=conversation.title)
    messages = history(conversation)
    ctx = tools.Context.for_user(user)
    try:
        for round_no in range(rounds + 1):
            message = yield from _stream(request_args(conversation, messages, final=round_no == rounds))
            usage = usage_dict(message.usage)
            _record_usage(conversation, usage)
            if message.stop_reason == "refusal":
                category = getattr(message.stop_details, "category", None) if message.stop_details else None
                logger.warning("Assistant: refusal (category=%s)", category)
                yield Event("error", {"message": str(REFUSED)})
                return
            content = echo_content(message.content)
            calls = [b for b in content if b.get("type") == "tool_use"]
            if message.stop_reason == "max_tokens" and calls:
                # A cut-off tool input still parses: never run it, and keep it out of the history.
                yield Event("error", {"message": str(TOO_LONG)})
                return
            _append(
                conversation,
                seq,
                Role.ASSISTANT,
                content,
                model=message.model or "",
                stop_reason=message.stop_reason or "",
                usage=usage,
            )
            seq += 1
            messages.append({"role": "assistant", "content": content})
            if message.stop_reason == "pause_turn":
                continue
            if not calls:
                logger.info(
                    "Assistant turn: model=%s rounds=%s input=%s output=%s cache_read=%s",
                    message.model,
                    round_no + 1,
                    usage["input_tokens"],
                    usage["output_tokens"],
                    usage["cache_read_input_tokens"],
                )
                yield Event("done", {"truncated": message.stop_reason == "max_tokens"})
                return
            results = yield from _run_tools(calls, ctx)
            _append(conversation, seq, Role.USER, results)
            seq += 1
            messages.append({"role": "user", "content": results})
    except anthropic.RateLimitError:
        logger.warning("Assistant: rate limited by the API")
        yield Event("error", {"message": str(BUSY)})
        return
    except anthropic.APIStatusError as exc:
        logger.error(
            "Assistant: API error %s (request %s)", exc.status_code, getattr(exc, "request_id", None)
        )
        yield Event("error", {"message": str(FAILED)})
        return
    except anthropic.APIConnectionError:
        logger.warning("Assistant: connection error or timeout")
        yield Event("error", {"message": str(FAILED)})
        return
    except ValueError:
        logger.error("Assistant: tool input could not be parsed after retries")
        yield Event("error", {"message": str(FAILED)})
        return
    yield Event("error", {"message": str(FAILED)})

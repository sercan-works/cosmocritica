"""The conversation loop with a scripted client: requests, tool rounds, storage, failures."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from cosmocritica.assistant import chat
from cosmocritica.assistant.checks import assistant_model_listed
from cosmocritica.assistant.models import Depth, Message, Role
from cosmocritica.assistant.prompts import SYSTEM_PROMPT

from .conftest import Block, message, text, thinking, tool_use

pytestmark = pytest.mark.django_db

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def turn(conversation, user, prompt="Merhaba"):
    return list(chat.run_turn(conversation, prompt, user))


def kinds(events):
    return [e.kind for e in events]


# --- the request ---------------------------------------------------------------------------


def test_request_args(member, settings):
    conversation = chat.start(member, Depth.DEEP)
    args = chat.request_args(conversation, [{"role": "user", "content": "x"}])
    assert args["model"] == "claude-sonnet-5-5"  # preselected
    assert args["output_config"] == {"effort": "high"}  # deep
    assert args["thinking"] == {
        "type": "adaptive",
        "block_binding": {"prefix_mismatch_behavior": "drop_block"},
    }
    assert args["system"] == [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}]
    assert args["cache_control"] == {"type": "ephemeral"}
    assert args["fallbacks"] == "default"
    assert set(args["betas"]) == {chat.BINDING_BETA, chat.FALLBACK_BETA}
    assert "tool_choice" not in args  # Opus 5.5 refuses forced tool use
    assert chat.request_args(conversation, [], final=True)["tool_choice"] == {"type": "none"}
    settings.COSMO_ASSISTANT = {**settings.COSMO_ASSISTANT, "fallbacks": False}
    args = chat.request_args(chat.start(member, Depth.STANDARD), [])
    assert "fallbacks" not in args
    assert args["betas"] == [chat.BINDING_BETA]
    assert args["output_config"] == {"effort": "medium"}


def test_model_and_depth_are_chosen_per_conversation(member):
    opus = chat.start(member, Depth.STANDARD, "claude-opus-5-5")
    assert chat.request_args(opus, [])["model"] == "claude-opus-5-5"
    assert chat.start(member, Depth.STANDARD, "claude-haiku-9").model == "claude-sonnet-5-5"  # not listed
    assert chat.start(member, "nope").depth == Depth.STANDARD


def test_cost_uses_the_price_of_the_conversation_model():
    usage = {
        "input_tokens": 1000,
        "output_tokens": 200,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 5000,
    }
    assert chat.cost(usage, "claude-opus-5-5") == Decimal("0.0090")
    assert chat.cost(usage, "claude-sonnet-5-5") == Decimal("0.0045")
    assert chat.cost(usage, "retired-model") == Decimal("0.0045")  # priced as the preselected one


def test_unlisted_preselected_model_fails_the_system_check(settings):
    assert assistant_model_listed(None) == []
    settings.COSMO_ASSISTANT = {**settings.COSMO_ASSISTANT, "model": "claude-haiku-5-5"}
    assert [error.id for error in assistant_model_listed(None)] == ["assistant.E001"]


def test_access_needs_the_permission(member, stranger, admin_user):
    assert chat.can_use(member)
    assert chat.can_use(admin_user)
    assert not chat.can_use(stranger)


# --- a plain answer ------------------------------------------------------------------------


def test_plain_answer_is_streamed_and_stored(fake, member):
    conversation = chat.start(member, Depth.STANDARD, "claude-opus-5-5")
    events = turn(conversation, member, "Bugün hangi transitler var?")
    assert kinds(events)[-1] == "done"
    assert (
        "".join(e.data["text"] for e in events if e.kind == "delta").strip()
        == "Merhaba, nasıl yardımcı olabilirim?"
    )
    prompt, answer = Message.objects.filter(conversation=conversation)
    assert prompt.role == Role.USER
    assert prompt.prompt_text == "Bugün hangi transitler var?"
    assert prompt.content[0]["text"].startswith("<bağlam>Şu an: ")  # the date rides in the user turn
    assert answer.role == Role.ASSISTANT
    assert answer.content == [{"type": "text", "text": "Merhaba, nasıl yardımcı olabilirim?"}]
    assert answer.model == "claude-opus-5-5"
    assert answer.usage["attempts"] == 1
    conversation.refresh_from_db()
    assert conversation.title == "Bugün hangi transitler var?"
    assert (conversation.input_tokens, conversation.output_tokens, conversation.cache_read_tokens) == (
        1000,
        200,
        5000,
    )
    assert conversation.cost_usd == Decimal("0.0090")  # 1000×4 + 200×20 + 5000×0.2 per million


def test_history_is_only_appended(fake, member):
    conversation = chat.start(member, Depth.STANDARD)
    turn(conversation, member, "Birinci")
    turn(conversation, member, "İkinci")
    first, second = fake.calls
    assert second["messages"][: len(first["messages"])] == first["messages"]  # unchanged prefix
    assert second["messages"][1]["role"] == "assistant"
    assert second["system"] == first["system"]
    assert second["tools"] == first["tools"]


# --- tool rounds ---------------------------------------------------------------------------


def test_tool_round_runs_our_tool_and_answers(fake, member, ayse):
    fake.script = [
        message(
            thinking(),
            text("Önce kişilerinize bakayım."),
            tool_use("list_people", {}),
            stop_reason="tool_use",
        ),
        message(text("Ayşe kayıtlı."), stop_reason="end_turn"),
    ]
    conversation = chat.start(member, Depth.STANDARD)
    events = turn(conversation, member, "Ayşe kim?")
    tool_events = [e.data for e in events if e.kind == "tool"]
    assert [(t["name"], t["state"]) for t in tool_events] == [
        ("list_people", "running"),
        ("list_people", "done"),
    ]
    assert tool_events[0]["label"] == "Kişileriniz"
    assert kinds(events)[-1] == "done"

    roles = list(Message.objects.filter(conversation=conversation).values_list("role", flat=True))
    assert roles == ["user", "assistant", "user", "assistant"]
    results = Message.objects.get(conversation=conversation, seq=3).content
    assert results[0]["type"] == "tool_result"
    assert results[0]["tool_use_id"] == "toolu_1"
    assert "Ayşe" in results[0]["content"]
    assert "is_error" not in results[0]
    # The second request carries the first answer (thinking included) and the tool result.
    sent = fake.calls[1]["messages"]
    assert sent[1]["content"][0] == {"type": "thinking", "thinking": "", "signature": "sig"}
    assert sent[2]["content"] == results
    conversation.refresh_from_db()
    assert conversation.output_tokens == 400  # both requests counted


def test_failed_tool_goes_back_as_an_error(fake, member):
    fake.script = [
        message(tool_use("astrology_natal_chart", {"subject": {}}), stop_reason="tool_use"),
        message(text("Doğum bilgisi gerekiyor.")),
    ]
    conversation = chat.start(member, Depth.STANDARD)
    events = turn(conversation, member)
    assert [e.data["state"] for e in events if e.kind == "tool"] == ["running", "error"]
    result = Message.objects.get(conversation=conversation, seq=3).content[0]
    assert result["is_error"] is True


def test_round_cap_forces_an_answer_without_tools(fake, member, settings):
    settings.COSMO_ASSISTANT = {**settings.COSMO_ASSISTANT, "max_rounds": 1}
    fake.script = [
        message(tool_use("list_people", {}), stop_reason="tool_use"),
        message(text("Elimdekilerle yanıtlıyorum.")),
    ]
    events = turn(chat.start(member, Depth.STANDARD), member)
    assert kinds(events)[-1] == "done"
    assert "tool_choice" not in fake.calls[0]
    assert fake.calls[1]["tool_choice"] == {"type": "none"}


# --- refusals, limits and errors -----------------------------------------------------------


def test_refusal_is_not_stored(fake, member):
    fake.script = [message(text("Kısmi"), stop_reason="refusal")]
    conversation = chat.start(member, Depth.STANDARD)
    events = turn(conversation, member)
    assert events[-1].kind == "error"
    assert events[-1].data["message"] == str(chat.REFUSED)
    assert list(conversation.messages.values_list("role", flat=True)) == ["user"]
    conversation.refresh_from_db()
    assert conversation.input_tokens == 1000  # a refusal is still billed


def test_cut_off_tool_call_is_never_run(fake, member, monkeypatch):
    ran = []
    monkeypatch.setattr(chat.tools, "run", lambda *a: ran.append(a) or ("{}", False))
    fake.script = [message(tool_use("list_people", {}), stop_reason="max_tokens")]
    conversation = chat.start(member, Depth.STANDARD)
    events = turn(conversation, member)
    assert events[-1].data["message"] == str(chat.TOO_LONG)
    assert ran == []
    assert conversation.messages.count() == 1


def test_cut_off_text_answer_is_kept(fake, member):
    fake.script = [message(text("Uzun bir yanıt"), stop_reason="max_tokens")]
    conversation = chat.start(member, Depth.STANDARD)
    events = turn(conversation, member)
    assert events[-1].kind == "done"
    assert events[-1].data == {"truncated": True}
    assert conversation.messages.count() == 2


def test_fallback_answer_drops_what_the_declined_model_left(fake, member):
    fallback = Block(
        type="fallback", **{"from": {"model": "claude-opus-5-5"}, "to": {"model": "claude-opus-5"}}
    )
    fake.script = [
        message(
            thinking(),
            text("Başlangıç "),
            tool_use("list_people", {}, "toolu_old"),
            fallback,
            thinking(),
            text("devamı."),
            model="claude-opus-5",
        )
    ]
    conversation = chat.start(member, Depth.STANDARD)
    turn(conversation, member)
    stored = conversation.messages.get(role=Role.ASSISTANT)
    assert [b["type"] for b in stored.content] == ["text", "fallback", "thinking", "text"]
    assert stored.model == "claude-opus-5"


def test_unparseable_tool_input_asks_again(fake, member):
    fake.stream_errors = [ValueError("bad json"), None]
    events = turn(chat.start(member, Depth.STANDARD), member)
    assert "reset" in kinds(events)
    assert kinds(events)[-1] == "done"
    assert len(fake.calls) == 2


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            anthropic.RateLimitError("slow", response=httpx2.Response(429, request=REQUEST), body=None),
            chat.BUSY,
        ),
        (
            anthropic.InternalServerError("down", response=httpx2.Response(500, request=REQUEST), body=None),
            chat.FAILED,
        ),
        (anthropic.APIConnectionError(request=REQUEST), chat.FAILED),
    ],
)
def test_api_errors_end_the_turn_with_a_message(fake, member, error, expected):
    fake.errors = [error]
    conversation = chat.start(member, Depth.STANDARD)
    events = turn(conversation, member)
    assert events[-1].kind == "error"
    assert events[-1].data["message"] == str(expected)
    assert conversation.messages.count() == 1  # the typed message stays; the next turn can follow it


def test_fallback_usage_counts_every_attempt():
    usage = SimpleNamespace(
        iterations=[
            SimpleNamespace(
                input_tokens=10, output_tokens=5, cache_creation_input_tokens=0, cache_read_input_tokens=0
            ),
            SimpleNamespace(
                input_tokens=20, output_tokens=7, cache_creation_input_tokens=3, cache_read_input_tokens=4
            ),
        ]
    )
    assert chat.usage_dict(usage) == {
        "input_tokens": 30,
        "output_tokens": 12,
        "cache_creation_input_tokens": 3,
        "cache_read_input_tokens": 4,
        "attempts": 2,
    }


def test_daily_cap_and_lock(member, settings):
    settings.COSMO_ASSISTANT = {**settings.COSMO_ASSISTANT, "daily_messages": 2}
    chat.count_one(member)
    assert not chat.cap_reached(member)
    chat.count_one(member)
    assert chat.cap_reached(member)
    assert chat.used_today(member) == 2
    conversation = chat.start(member, Depth.STANDARD)
    assert chat.lock(conversation)
    assert not chat.lock(conversation)
    chat.unlock(conversation)
    assert chat.lock(conversation)

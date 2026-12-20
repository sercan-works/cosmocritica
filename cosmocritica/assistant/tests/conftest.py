"""Assistant test fixtures: people, accounts with the permission, and a scripted Anthropic client."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from types import SimpleNamespace

import pytest
from django.contrib.auth.models import Permission

from cosmocritica.accounts.models import User
from cosmocritica.assistant import chat
from cosmocritica.charts.models import Person
from cosmocritica.core.testing import person_fields


class Block(SimpleNamespace):
    """A response content block, as the SDK returns it (only what the loop reads)."""

    def to_dict(self, mode: str = "python") -> dict:
        return dict(vars(self))


def text(value: str) -> Block:
    return Block(type="text", text=value)


def thinking() -> Block:
    return Block(type="thinking", thinking="", signature="sig")


def tool_use(name: str, data: dict, ident: str = "toolu_1") -> Block:
    return Block(type="tool_use", id=ident, name=name, input=data)


def message(*blocks: Block, stop_reason: str = "end_turn", model: str = "claude-opus-5-5", iterations=None):
    return SimpleNamespace(
        stop_reason=stop_reason,
        stop_details=None,
        model=model,
        content=list(blocks),
        usage=SimpleNamespace(
            input_tokens=1000,
            output_tokens=200,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=5000,
            iterations=iterations,
        ),
    )


class FakeStream:
    def __init__(self, final, error=None):
        self.final, self.error = final, error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        for block in self.final.content:
            if block.type == "text":
                for piece in block.text.split(" "):
                    yield SimpleNamespace(type="text", text=piece + " ")
        if self.error:
            raise self.error

    def get_final_message(self):
        return self.final


class FakeClient:
    """Answers each request with the next scripted message (the last one repeats)."""

    def __init__(self):
        self.calls: list[dict] = []
        self.script: list = [message(text("Merhaba, nasıl yardımcı olabilirim?"))]
        self.errors: list = []  # raised when a request opens, one per request, None = no error
        self.stream_errors: list = []  # raised after the text streamed
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kwargs):
        # The loop appends to the messages list it sends: keep a snapshot of what went out.
        self.calls.append({**kwargs, "messages": [dict(m) for m in kwargs["messages"]]})
        if self.errors and (error := self.errors.pop(0)):
            raise error
        stream_error = self.stream_errors.pop(0) if self.stream_errors else None
        final = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        return FakeStream(final, stream_error)


@pytest.fixture
def fake(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(chat, "get_client", lambda: client)
    return client


@pytest.fixture
def configured(settings):
    settings.ANTHROPIC_API_KEY = "test-key"


def grant(user: User) -> User:
    user.user_permissions.add(
        Permission.objects.get(codename="use_assistant", content_type__app_label="assistant")
    )
    return User.objects.get(pk=user.pk)  # fresh permission cache


@pytest.fixture
def member(db):
    return grant(User.objects.create_user("uye@example.com", "x" * 12))


@pytest.fixture
def stranger(db):
    return User.objects.create_user("baska@example.com", "x" * 12)


def make_person(owner, **overrides) -> Person:
    return Person.objects.create(**person_fields(owner=owner, **overrides))


@pytest.fixture
def ayse(member, cities):
    return make_person(member, name="Ayşe", city=cities["izmir"], is_self=True)


@pytest.fixture
def can(member, cities):
    return make_person(
        member,
        name="Can",
        birth_date=date(1987, 3, 2),
        birth_time=time(8, 15),
        birth_utc=datetime(1987, 3, 2, 6, 15, tzinfo=UTC),
        city=cities["istanbul"],
        place_label="İstanbul, Türkiye",
        latitude="41.013840",
        longitude="28.949660",
    )

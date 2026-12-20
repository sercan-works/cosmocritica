"""Assistant pages: who gets in, streaming, limits, deleting."""

from __future__ import annotations

import json

import pytest
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.assistant import chat
from cosmocritica.assistant.models import Conversation, Depth
from cosmocritica.legal.models import ConsentRecord

from .conftest import message, text, tool_use

pytestmark = pytest.mark.django_db

EVENT_STREAM = "text/event-stream, application/json"


def events(response) -> list[tuple[str, dict]]:
    body = b"".join(response.streaming_content).decode()
    out = []
    for block in body.strip().split("\n\n"):
        kind_line, data_line = block.split("\n")
        out.append((kind_line.removeprefix("event: "), json.loads(data_line.removeprefix("data: "))))
    return out


def start(client, text_="Merhaba", *, depth="standard", model="", stream=True):
    data = {"message": text_, "depth": depth} | ({"model": model} if model else {})
    headers = {"accept": EVENT_STREAM} if stream else {}
    return client.post(reverse("assistant:new"), data, headers=headers)


@pytest.fixture
def signed_in(client, member):
    client.force_login(member)
    return client


# --- access --------------------------------------------------------------------------------


def test_urls_are_turkish():
    assert reverse("assistant:index") == "/asistan/"
    assert reverse("assistant:new") == "/asistan/gonder/"


def test_signed_out_visitors_go_to_sign_in(client):
    response = client.get(reverse("assistant:index"))
    assert response.status_code == 302
    assert "/hesap/" in response["Location"]


def test_accounts_without_the_permission_get_404(client, stranger):
    client.force_login(stranger)
    assert client.get(reverse("assistant:index")).status_code == 404
    assert client.post(reverse("assistant:new"), {"message": "x"}).status_code == 404


def test_owner_and_permitted_accounts_get_in(client, member, configured):
    client.force_login(member)
    assert client.get(reverse("assistant:index")).status_code == 200
    client.force_login(User.objects.create_superuser("sahip@example.com", "x" * 12))
    page = client.get(reverse("assistant:index")).content.decode()
    assert "data-assistant-form" in page
    assert 'name="consent"' not in page  # private tool: no consent step


def test_panel_menu_links_to_the_assistant_only_with_the_permission(client, member, stranger):
    client.force_login(member)
    assert reverse("assistant:index") in client.get(reverse("accounts:panel")).content.decode()
    client.force_login(stranger)
    assert reverse("assistant:index") not in client.get(reverse("accounts:panel")).content.decode()


def test_without_a_key_the_page_says_so(signed_in, settings):
    settings.ANTHROPIC_API_KEY = ""
    page = signed_in.get(reverse("assistant:index")).content.decode()
    assert "ANTHROPIC_API_KEY" in page
    assert "data-assistant-form" not in page
    assert start(signed_in).status_code == 503


# --- sending -------------------------------------------------------------------------------


def test_new_conversation_streams(signed_in, member, configured, fake):
    response = start(signed_in, "Ayşe'nin haritasını yorumla", depth="deep")
    assert response["Content-Type"].startswith("text/event-stream")
    got = events(response)
    conversation = Conversation.objects.get()
    assert got[0] == (
        "conversation",
        {
            "url": conversation.get_absolute_url(),
            "send_url": reverse("assistant:send", args=[conversation.public_id]),
        },
    )
    middle = [k for k, _ in got][1:-1]
    assert middle
    assert set(middle) == {"delta"}
    kind, done = got[-1]
    assert kind == "done"
    assert "Merhaba, nasıl yardımcı olabilirim?" in done["html"]
    assert conversation.owner == member
    assert conversation.depth == Depth.DEEP
    assert fake.calls[0]["output_config"] == {"effort": "high"}
    assert not ConsentRecord.objects.exists()
    assert chat.used_today(member) == 1
    assert chat.lock(conversation)  # released after the stream


def test_model_choice_stays_with_the_conversation(signed_in, configured, fake):
    page = signed_in.get(reverse("assistant:index")).content.decode()
    assert '<option value="claude-sonnet-5-5" selected>Claude Sonnet 5.5</option>' in page
    assert '<option value="claude-opus-5-5">Claude Opus 5.5</option>' in page
    events(start(signed_in, model="claude-opus-5-5"))
    conversation = Conversation.objects.get()
    assert conversation.model == "claude-opus-5-5"
    assert fake.calls[0]["model"] == "claude-opus-5-5"
    page = signed_in.get(conversation.get_absolute_url()).content.decode()
    assert "Claude Opus 5.5 · Standart" in page
    assert 'name="model"' not in page  # chosen once


def test_follow_up_goes_to_the_same_conversation(signed_in, configured, fake):
    events(start(signed_in))
    conversation = Conversation.objects.get()
    response = signed_in.post(
        reverse("assistant:send", args=[conversation.public_id]),
        {"message": "Devam"},
        headers={"accept": EVENT_STREAM},
    )
    assert events(response)[0][0] == "delta"  # no "conversation" event the second time
    assert conversation.messages.count() == 4


def test_without_javascript_the_answer_waits_and_redirects(signed_in, configured, fake):
    response = start(signed_in, stream=False)
    conversation = Conversation.objects.get()
    assert response.status_code == 302
    assert response["Location"] == conversation.get_absolute_url()
    page = signed_in.get(conversation.get_absolute_url()).content.decode()
    assert "Merhaba, nasıl yardımcı olabilirim?" in page


def test_conversation_page_shows_markdown_and_tool_labels(signed_in, configured, fake, ayse):
    fake.script = [
        message(
            tool_use("human_design_chart", {"subject": {"person_id": str(ayse.public_id)}}),
            stop_reason="tool_use",
        ),
        message(text("**Ayşe** bir <script>x</script> Jeneratör.")),
    ]
    events(start(signed_in))
    page = signed_in.get(Conversation.objects.get().get_absolute_url()).content.decode()
    assert "Human Design haritası · Ayşe" in page
    assert "<strong>Ayşe</strong>" in page
    assert "<script>x</script>" not in page


def test_someone_elses_conversation_is_404(client, member, configured, fake):
    other = chat.start(User.objects.create_user("o@example.com", "x" * 12), Depth.STANDARD)
    client.force_login(member)
    assert client.get(other.get_absolute_url()).status_code == 404
    assert client.post(reverse("assistant:send", args=[other.public_id]), {"message": "x"}).status_code == 404
    assert client.post(reverse("assistant:delete", args=[other.public_id])).status_code == 404


def test_limits(signed_in, member, configured, fake, settings):
    long_text = "x" * (settings.COSMO_ASSISTANT["max_message_chars"] + 1)
    assert start(signed_in, long_text).status_code == 400
    assert start(signed_in, "   ").status_code == 400

    events(start(signed_in))
    conversation = Conversation.objects.get()
    chat.lock(conversation)
    url = reverse("assistant:send", args=[conversation.public_id])
    assert signed_in.post(url, {"message": "x"}, headers={"accept": EVENT_STREAM}).status_code == 409
    chat.unlock(conversation)

    settings.COSMO_ASSISTANT = {**settings.COSMO_ASSISTANT, "daily_messages": 1}
    response = signed_in.post(url, {"message": "x"}, headers={"accept": EVENT_STREAM})
    assert response.status_code == 429
    assert len(fake.calls) == 1


def test_delete(signed_in, configured, fake):
    events(start(signed_in))
    conversation = Conversation.objects.get()
    response = signed_in.post(reverse("assistant:delete", args=[conversation.public_id]))
    assert response.status_code == 302
    assert not Conversation.objects.exists()

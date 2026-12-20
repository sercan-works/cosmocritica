"""Opening the assistant from a chart page: the button, the ready question, the people's ids."""

from __future__ import annotations

import pytest
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.assistant import focus
from cosmocritica.assistant.models import Conversation
from cosmocritica.charts.models import Chart, ChartMember

from .conftest import make_person

pytestmark = pytest.mark.django_db


def make_chart(owner, module, kind, *people) -> Chart:
    chart = Chart.objects.create(module=module, kind=kind, title="Harita", owner=owner)
    for order, person in enumerate(people):
        ChartMember.objects.create(
            chart=chart, person=person, role="self" if order == 0 else "other", order=order
        )
    return chart


def ask_url(chart) -> str:
    return f"{reverse('assistant:index')}?harita={chart.public_id}"


def test_chart_page_has_the_button_for_the_permitted_owner(client, member, stranger, ayse, cities):
    chart = make_chart(member, "humandesign", "personal", ayse)
    client.force_login(member)
    page = client.get(chart.get_absolute_url()).content.decode()
    assert "AI ile incele" in page
    assert ask_url(chart) in page

    theirs = make_chart(stranger, "astrology", "natal", make_person(stranger, city=cities["izmir"]))
    client.force_login(stranger)  # their own chart, but no assistant permission
    assert "AI ile incele" not in client.get(theirs.get_absolute_url()).content.decode()


def test_only_hd_and_astrology_charts_are_read():
    assert focus.supports(Chart(module="humandesign", kind="penta"))
    assert focus.supports(Chart(module="astrology", kind="synastry"))
    assert not focus.supports(Chart(module="tarot", kind="reading"))


def test_chart_link_fills_in_the_question(client, member, ayse, can, configured):
    chart = make_chart(member, "humandesign", "composite", ayse, can)
    client.force_login(member)
    page = client.get(ask_url(chart)).content.decode()
    assert "Ayşe ve Can · Human Design ilişki haritası" in page
    assert f'name="harita" value="{chart.public_id}"' in page
    assert "Ayşe ve Can arasındaki Human Design ilişkisini incele" in page


def test_someone_elses_or_a_broken_chart_link_is_ignored(client, member, stranger, cities, configured):
    theirs = make_chart(stranger, "astrology", "natal", make_person(stranger, city=cities["izmir"]))
    client.force_login(member)
    assert 'name="harita"' not in client.get(ask_url(theirs)).content.decode()
    page = client.get(reverse("assistant:index") + "?harita=yok").content.decode()
    assert 'name="harita"' not in page


def test_first_message_gives_claude_the_people_ids(client, member, ayse, configured, fake):
    chart = make_chart(member, "astrology", "natal", ayse)
    client.force_login(member)
    data = {"message": "Haritayı incele", "depth": "standard", "harita": str(chart.public_id)}
    response = client.post(reverse("assistant:new"), data, headers={"accept": "text/event-stream"})
    b"".join(response.streaming_content)
    prompt = Conversation.objects.get().messages.order_by("seq").first()
    context = prompt.content[0]["text"]
    assert "Doğum haritası" in context
    assert f"Ayşe (person_id: {ayse.public_id})" in context
    assert prompt.prompt_text == "Haritayı incele"  # the note stays out of sight
    assert fake.calls[0]["messages"][0]["content"][0]["text"] == context


def test_follow_ups_and_other_users_charts_add_no_note(client, member, ayse, configured, fake):
    other = User.objects.create_user("baska@example.com", "x" * 12)
    theirs = make_chart(other, "astrology", "natal", make_person(other, name="Ece"))
    client.force_login(member)
    data = {"message": "Merhaba", "harita": str(theirs.public_id)}
    b"".join(
        client.post(reverse("assistant:new"), data, headers={"accept": "text/event-stream"}).streaming_content
    )
    assert "person_id" not in Conversation.objects.get().messages.first().content[0]["text"]


def test_a_question_for_every_kind(member, ayse, can, cities):
    ece = make_person(member, name="Ece", city=cities["izmir"])
    for module, kind in focus.KINDS:
        people = (
            (ayse,) if kind in {"personal", "natal"} else (ayse, can, ece) if kind == "penta" else (ayse, can)
        )
        found = focus.Focus(make_chart(member, module, kind, *people), people)
        assert found.question.startswith(found.names)
        assert ("Human Design" in found.question) == (module == "humandesign")
    assert (
        focus.Focus(Chart(module="humandesign", kind="penta"), (ayse, can, ece)).names == "Ayşe, Can ve Ece"
    )

"""Rising-sign finder flows: start → story → questions → result → set the time (real ephemeris)."""

from __future__ import annotations

import json
import re
from datetime import date, time

import pytest
from django.test import Client, override_settings
from django.urls import reverse
from django.utils.html import escape

from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.charts.models import Chart, Person, TimeAccuracy
from cosmocritica.core.antibot import antibot_data
from cosmocritica.core.testing import BROWSER_UA
from cosmocritica.modules.astrology.engine.rectification import MAX_QUESTIONS, SKIP
from cosmocritica.modules.astrology.models import Rectification, RectificationStatus
from cosmocritica.modules.astrology.rectify import services
from cosmocritica.modules.astrology.rectify import texts as T
from cosmocritica.modules.astrology.rectify import views as rectify_views

START = reverse("astrology:rectify-start")


def start_post(city, **overrides) -> dict:
    data = {
        "name": "Ayşe",
        "birth_date": "1995-06-15",
        "time_accuracy": "unknown",
        "place": city.display_name,
        "city_id": str(city.pk),
        "time_window": "60",
        "is_self": "on",
    }
    data.update(overrides)
    return {**data, **antibot_data()}


def begin(client, city, **overrides) -> Rectification:
    response = client.post(START, start_post(city, **overrides))
    assert response.status_code == 302, response.content.decode()[:2000]
    session = Rectification.objects.latest("created_at")
    assert response["Location"] == url(session)
    return session


def url(session: Rectification) -> str:
    return reverse("astrology:rectify", kwargs={"public_id": session.public_id})


def step(client, session, action: str, **data):
    return client.post(url(session), {"action": action, **data})


def to_questions(client, session):
    """Story → family → events → questions (nothing added on the way)."""
    assert step(client, session, "to_family").status_code == 302
    assert step(client, session, "to_events").status_code == 302
    assert step(client, session, "to_questions").status_code == 302


def anchor(client, session, **data):
    fields = {"moment": "birth", "relation": "after", "teller": "mother", "channel": "unknown", **data}
    return step(client, session, "add_anchor", **fields)


def question_key(html: str) -> str | None:
    match = re.search(r'data-question="([a-z_]+)"', html)
    return match.group(1) if match else None


# --- wiring --------------------------------------------------------------------------


def test_urls_are_turkish():
    assert START == "/astroloji/yukselen-bul/"


def test_start_page_and_its_entry_points(client, db):
    assert client.get(START).status_code == 200
    # The astrology page and the "new chart" chooser list it next to the chart kinds.
    for page in (reverse("astrology:index"), reverse("charts:new")):
        assert f'href="{START}"' in client.get(page).content.decode(), page
    # The natal form offers it when the time is unknown.
    html = client.get(reverse("astrology:natal-create")).content.decode()
    hint = re.search(r'<p[^>]*data-show-when="unknown"[^>]*data-rectify-hint[^>]*>.*?</p>', html, re.S)
    assert hint is not None
    assert f'href="{START}"' in hint.group(0)


def test_a_natal_chart_without_a_time_links_to_the_finder(client, cities):
    response = client.post(
        reverse("astrology:natal-create"), start_post(cities["istanbul"], time_accuracy="unknown")
    )
    assert response.status_code == 302
    html = client.get(response["Location"]).content.decode()
    assert "data-rectify-hint" in html
    assert f'href="{START}"' in html
    # Nobody else gets the link.
    assert (
        "data-rectify-hint"
        not in Client(HTTP_USER_AGENT=BROWSER_UA).get(response["Location"]).content.decode()
    )


# --- start ---------------------------------------------------------------------------


def test_start_creates_a_story_session(client, cities):
    session = begin(client, cities["istanbul"])
    assert session.status == RectificationStatus.STORY
    assert not session.calibration
    assert session.person.time_accuracy == TimeAccuracy.UNKNOWN
    html = client.get(url(session)).content.decode()
    assert "Doğum hikâyesi" in html
    # That day's prayer times in İstanbul (Diyanet: ikindi 17:09, akşam 20:44).
    assert "17:09" in html
    assert "20:44" in html


def test_a_documented_time_sends_to_the_natal_chart(client, cities):
    response = client.post(START, start_post(cities["istanbul"], document_time="on"))
    assert response.status_code == 422
    html = response.content.decode()
    assert "data-time-documented" in html
    assert f'href="{reverse("astrology:natal-create")}"' in html
    assert not Rectification.objects.exists()
    log = ActivityLog.objects.get(event=EventType.FORM_INVALID)
    assert log.object_type == "astrology.rectify.start"
    assert log.metadata["fields"] == ["document_time"]


def test_uncertain_date_is_kept_and_shown(client, cities):
    session = begin(client, cities["istanbul"], date_uncertain="on")
    assert session.date_uncertain
    assert "Doğum tarihinden emin olmadığını" in client.get(url(session)).content.decode()


# --- story ---------------------------------------------------------------------------


def test_add_and_remove_a_memory(client, cities):
    session = begin(client, cities["istanbul"])
    response = anchor(
        client, session, moment="news", mark="ikindi_ezani", teller="witness", channel="present"
    )
    assert response.status_code == 302
    session.refresh_from_db()
    assert len(session.anchors) == 1
    stored = session.anchors[0]
    assert (stored["key"], stored["moment"], stored["mark"], stored["channel"]) == (
        "a1",
        "news",
        "ikindi_ezani",
        "present",
    )
    assert escape(T.anchor_sentence(stored)) in client.get(url(session)).content.decode()

    assert step(client, session, "remove_anchor", key="a1").status_code == 302
    session.refresh_from_db()
    assert session.anchors == []


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"relation": "after"}, "mark"),
        ({"relation": "between", "mark": "ikindi_ezani"}, "until"),
        ({"relation": "around", "mark": "clock"}, "clock"),
        ({"relation": "during"}, "day_part"),
    ],
)
def test_incomplete_memory_is_refused(client, cities, data, field):
    session = begin(client, cities["istanbul"])
    response = anchor(client, session, **data)
    assert response.status_code == 422
    assert field in response.context["form"].errors
    session.refresh_from_db()
    assert session.anchors == []


def test_fields_the_relation_does_not_use_are_ignored(client, cities):
    session = begin(client, cities["istanbul"])
    response = anchor(client, session, relation="during", day_part="ikindi", mark="sunrise", clock="09:00")
    assert response.status_code == 302
    session.refresh_from_db()
    assert session.anchors[0]["day_part"] == "ikindi"
    assert session.anchors[0].get("mark") is None


def test_memories_are_capped(client, cities):
    session = begin(client, cities["istanbul"])
    for _ in range(services.MAX_ANCHORS):
        assert anchor(client, session, mark="sunrise").status_code == 302
    assert anchor(client, session, mark="sunrise").status_code == 422
    session.refresh_from_db()
    assert len(session.anchors) == services.MAX_ANCHORS


# --- questions and result ------------------------------------------------------------


def test_questions_until_the_result(client, cities):
    session = begin(client, cities["istanbul"])
    to_questions(client, session)
    asked = []
    for _ in range(MAX_QUESTIONS + 1):
        html = client.get(url(session)).content.decode()
        key = question_key(html)
        if key is None:
            break
        assert key not in asked
        asked.append(key)
        option = next(iter(T.QUESTIONS[key]["options"]))
        assert step(client, session, "answer", question=key, option=option).status_code == 302
    session.refresh_from_db()
    assert session.status == RectificationStatus.DONE
    assert session.stop_reason in {"confident", "enough", "exhausted"}
    assert len(session.answers) == len(asked) <= MAX_QUESTIONS
    assert session.predicted_sign == session.report["signs"][0]["sign"]
    html = client.get(url(session)).content.decode()
    assert "En olası yükselen" in html
    assert "Neden bu sonuç?" in html
    assert html.count("data-sign=") == len(session.report["signs"])


def test_double_submit_and_unknown_answers(client, cities):
    session = begin(client, cities["istanbul"])
    to_questions(client, session)
    key = question_key(client.get(url(session)).content.decode())
    step(client, session, "answer", question=key, option=SKIP)
    step(client, session, "answer", question=key, option=SKIP)
    session.refresh_from_db()
    assert session.answers == [{"question": key, "option": SKIP}]
    nxt = question_key(client.get(url(session)).content.decode())
    assert nxt != key
    assert step(client, session, "answer", question=nxt, option="nope").status_code == 422


def test_early_result_and_resume(client, cities):
    session = begin(client, cities["istanbul"])
    to_questions(client, session)
    step(client, session, "finish")
    session.refresh_from_db()
    assert (session.status, session.stop_reason) == (RectificationStatus.DONE, "early")
    html = client.get(url(session)).content.decode()
    assert escape(str(T.STOP_REASONS["early"])) in html
    # No evidence: the time ranges cover the whole day and are not shown, nor the "set time" form.
    assert "data-ranges" not in html
    assert "data-apply" not in html
    step(client, session, "resume")
    session.refresh_from_db()
    assert (session.status, session.stop_reason) == (RectificationStatus.QUESTIONS, "")


def test_going_back_keeps_the_answers(client, cities):
    session = begin(client, cities["istanbul"])
    to_questions(client, session)
    key = question_key(client.get(url(session)).content.decode())
    step(client, session, "answer", question=key, option=SKIP)
    step(client, session, "back_to_events")
    session.refresh_from_db()
    assert session.status == RectificationStatus.EVENTS
    step(client, session, "back_to_family")
    session.refresh_from_db()
    assert session.status == RectificationStatus.FAMILY
    step(client, session, "back_to_story")
    session.refresh_from_db()
    assert session.status == RectificationStatus.STORY
    assert len(session.answers) == 1


def test_steps_out_of_order_change_nothing(client, cities):
    session = begin(client, cities["istanbul"])
    step(client, session, "apply")
    step(client, session, "answer", question="first_impression", option="fire")
    session.refresh_from_db()
    assert session.status == RectificationStatus.STORY
    assert session.answers == []


# --- setting the time ----------------------------------------------------------------


def test_a_precise_memory_sets_the_birth_time(client, cities):
    session = begin(client, cities["istanbul"])
    anchor(client, session, relation="around", mark="clock", clock="14:00")
    to_questions(client, session)
    # The memory alone makes one rising sign likely enough: the result comes at once.
    html = client.get(url(session)).content.decode()
    session.refresh_from_db()
    assert (session.status, session.stop_reason) == (RectificationStatus.DONE, "confident")
    assert "data-ranges" in html
    assert "data-apply" in html

    response = step(client, session, "apply")
    assert response.status_code == 302
    chart = Chart.objects.get(module="astrology", kind="natal")
    assert response["Location"] == chart.get_absolute_url()
    person = Person.objects.get(pk=session.person_id)
    assert person.time_accuracy == TimeAccuracy.APPROX
    assert time(13, 30) <= person.birth_time <= time(14, 30)
    assert person.time_window_minutes in services.WINDOW_CHOICES
    session.refresh_from_db()
    assert session.applied_at is not None
    assert client.get(response["Location"]).status_code == 200


def test_trial_with_a_known_time_compares_and_never_sets_it(client, cities):
    session = begin(client, cities["istanbul"], time_accuracy="exact", birth_time="14:00")
    assert session.calibration
    html = client.get(url(session)).content.decode()
    assert "Deneme modundasın" in html
    anchor(client, session, relation="around", mark="clock", clock="14:00")
    to_questions(client, session)
    html = client.get(url(session)).content.decode()
    session.refresh_from_db()
    assert session.status == RectificationStatus.DONE
    assert session.true_sign == services.true_sign(session.person)
    assert session.true_rank == 1
    assert session.true_share > 0.5
    assert "data-calibration" in html
    assert "data-apply" not in html

    before = Person.objects.get(pk=session.person_id).birth_time
    step(client, session, "apply")
    assert Person.objects.get(pk=session.person_id).birth_time == before
    assert not Chart.objects.exists()


# --- family --------------------------------------------------------------------------


def to_family(client, session):
    assert step(client, session, "to_family").status_code == 302
    session.refresh_from_db()
    assert session.status == RectificationStatus.FAMILY


def relative(client, session, **data):
    return step(client, session, "add_relative", **{"kin": "mother", **data})


def test_story_leads_to_the_family_step(client, cities):
    session = begin(client, cities["istanbul"])
    # Straight to the questions is not a move the story step allows.
    step(client, session, "to_questions")
    session.refresh_from_db()
    assert session.status == RectificationStatus.STORY
    to_family(client, session)
    html = client.get(url(session)).content.decode()
    assert "Aile tarihleri" in html
    assert "data-relative-form" in html


def test_a_relative_from_a_date_keeps_only_positions(client, cities):
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    people = Person.objects.count()
    assert relative(client, session, birth_date="1965-03-12").status_code == 302
    session.refresh_from_db()
    assert Person.objects.count() == people  # no person record for the relative
    (stored,) = session.relatives
    assert stored["kin"] == "mother"
    assert stored["time_known"] is False
    assert [p["name"] for p in stored["points"]] == ["sun", "moon", "saturn"]
    # The date itself is not kept anywhere in the session.
    blob = json.dumps(session.relatives)
    assert "1965" not in blob
    assert "03-12" not in blob
    html = client.get(url(session)).content.decode()
    assert "Annen" in html
    assert "Güneş Balık 21°" in html

    assert step(client, session, "remove_relative", key=stored["key"]).status_code == 302
    session.refresh_from_db()
    assert session.relatives == []


def test_a_relative_from_a_saved_person_brings_time_and_place(client, cities):
    city = cities["istanbul"]
    saved = start_post(city, name="Fatma", birth_date="1965-03-12", time_accuracy="exact", birth_time="10:30")
    saved["is_self"] = ""
    assert client.post(reverse("astrology:natal-create"), saved).status_code == 302
    fatma = Person.objects.get(name="Fatma")
    session = begin(client, city)
    to_family(client, session)
    html = client.get(url(session)).content.decode()
    assert f'value="{fatma.public_id}"' in html
    # The session's own person is not offered as a relative.
    assert f'value="{session.person.public_id}"' not in html

    assert relative(client, session, saved=str(fatma.public_id)).status_code == 302
    session.refresh_from_db()
    (stored,) = session.relatives
    assert stored["person"] == str(fatma.public_id)
    assert stored["time_known"] is True
    assert {p["name"] for p in stored["points"]} == {"sun", "moon", "saturn", "asc", "mc"}
    assert all(p["spread"] == 0 for p in stored["points"])
    assert "Annen · Fatma" in client.get(url(session)).content.decode()


def test_someone_elses_person_cannot_be_picked(client, cities):
    other = Client(HTTP_USER_AGENT=BROWSER_UA)  # another visitor, with a browser
    theirs = start_post(cities["izmir"], name="Yabancı", birth_date="1960-01-01", is_self="")
    theirs.update(time_accuracy="exact", birth_time="12:00")
    assert other.post(reverse("astrology:natal-create"), theirs).status_code == 302
    stranger = Person.objects.get(name="Yabancı")
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    response = relative(client, session, saved=str(stranger.public_id))
    assert response.status_code == 422
    assert "saved" in response.context["form"].errors
    session.refresh_from_db()
    assert session.relatives == []


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({}, "birth_date"),
        ({"birth_date": "1700-01-01"}, "birth_date"),
        ({"birth_date": "2001-01-01"}, "birth_date"),  # a mother born after the person
        ({"kin": "child", "birth_date": "1990-01-01"}, "birth_date"),  # a child born before
        ({"kin": "uncle", "birth_date": "1960-01-01"}, "kin"),
    ],
)
def test_implausible_relatives_are_refused(client, cities, data, field):
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    response = relative(client, session, **data)
    assert response.status_code == 422
    assert field in response.context["form"].errors
    log = ActivityLog.objects.filter(event=EventType.FORM_INVALID).latest("pk")
    assert log.object_type == "astrology.rectify.family"


def test_one_mother_and_at_most_eight_relatives(client, cities):
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    assert relative(client, session, birth_date="1965-03-12").status_code == 302
    response = relative(client, session, birth_date="1966-04-01")
    assert response.status_code == 422
    assert "kin" in response.context["form"].errors
    session.refresh_from_db()
    assert len(session.relatives) == 1
    assert services.can_add_relative(session, "father")
    assert not services.can_add_relative(session, "mother")


def test_relatives_reach_the_result(client, cities):
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    relative(client, session, birth_date="1965-03-12")
    relative(client, session, kin="father", birth_date="1961-11-30")
    step(client, session, "to_events")
    step(client, session, "to_questions")
    step(client, session, "finish")
    session.refresh_from_db()
    keys = {e["key"] for e in session.report["evidence"]}
    assert keys == {"family:k1", "family:k2"}
    html = client.get(url(session)).content.decode()
    assert "data-relatives" in html
    assert "Baban" in html
    # Questions → back to the family step, relatives kept.
    step(client, session, "resume")
    step(client, session, "back_to_events")
    step(client, session, "back_to_family")
    session.refresh_from_db()
    assert session.status == RectificationStatus.FAMILY
    assert len(session.relatives) == 2


def test_family_explanation_names_the_hit(client, cities):
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    relative(client, session, birth_date="1965-03-12")
    session.refresh_from_db()
    hit = {"point": "sun", "target": "mc", "signs": ["scorpio"], "peak": 1.0}
    entry = {"key": "family:k1", "kind": "family", "meta": {"kin": "mother", "hits": [hit]}}
    assert rectify_views._reason(entry, "scorpio", session) == (
        "Akrep yükselende annenin Güneşi tepe noktana (MC) denk geliyor; bu Akrep lehine çalıştı."
    )
    # No hit for that sign: the date itself is named.
    assert rectify_views._reason(entry, "leo", session) == (
        "Annen için verdiğin doğum tarihi Aslan lehine çalıştı."
    )


def test_explanation_heading_only_when_reasons_follow(client, cities):
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    relative(client, session, birth_date="1965-03-12")
    session.refresh_from_db()
    hit = {"point": "sun", "target": "asc", "signs": ["virgo"], "peak": 1.0}
    entry = {"key": "family:k1", "kind": "family", "meta": {"kin": "mother", "hits": [hit]}}

    def lines(log_odds):
        session.report = {
            "evidence": [entry],
            "contrast": {
                "leader": "virgo",
                "runner_up": "cancer",
                "factors": [{"key": "family:k1", "log_odds": log_odds}],
            },
        }
        return rectify_views.explanation(session)

    weak = lines(0.05)
    assert not any("şunlar yarattı" in line for line in weak)
    assert "Başak ile Yengeç arasında belirgin bir fark yaratmadı" in weak[-1]
    strong = lines(0.3)
    assert strong[-2] == "Başak ile Yengeç arasındaki farkı en çok şunlar yarattı:"
    assert strong[-1] == "Başak yükselende annenin Güneşi yükselenine denk geliyor; bu Başak lehine çalıştı."


# --- life events ----------------------------------------------------------------------


def to_events(client, session):
    to_family(client, session)
    assert step(client, session, "to_events").status_code == 302
    session.refresh_from_db()
    assert session.status == RectificationStatus.EVENTS


def event(client, session, **data):
    return step(client, session, "add_event", **{"kind": "move", **data})


def test_family_leads_to_the_events_step(client, cities):
    session = begin(client, cities["istanbul"])
    to_family(client, session)
    step(client, session, "to_questions")  # not from the family step any more
    session.refresh_from_db()
    assert session.status == RectificationStatus.FAMILY
    to_events(client, session)
    html = client.get(url(session)).content.decode()
    assert "Hayat olayları" in html
    assert "data-event-form" in html
    assert '<optgroup label="Aileden">' in html


def test_add_and_remove_events(client, cities):
    session = begin(client, cities["istanbul"])
    to_events(client, session)
    assert event(client, session, year="2014", month="3", day="12").status_code == 302
    assert event(client, session, kind="marriage", year="2020").status_code == 302
    session.refresh_from_db()
    assert session.events == [
        {"key": "e1", "kind": "move", "year": 2014, "month": 3, "day": 12},
        {"key": "e2", "kind": "marriage", "year": 2020, "month": None, "day": None},
    ]
    html = client.get(url(session)).content.decode()
    assert "Taşınma · 12 Mart 2014" in html
    assert "Evlilik · 2020" in html
    assert step(client, session, "remove_event", key="e1").status_code == 302
    session.refresh_from_db()
    assert [e["key"] for e in session.events] == ["e2"]


def test_event_days_follow_the_precision():
    assert services.event_days({"year": 2014, "month": 3, "day": 12}) == (
        date(2014, 3, 12),
        date(2014, 3, 12),
    )
    assert services.event_days({"year": 2016, "month": 2, "day": None}) == (
        date(2016, 2, 1),
        date(2016, 2, 29),
    )
    assert services.event_days({"year": 2014, "month": 12, "day": None}) == (
        date(2014, 12, 1),
        date(2014, 12, 31),
    )
    assert services.event_days({"year": 2014, "month": None, "day": None}) == (
        date(2014, 1, 1),
        date(2014, 12, 31),
    )


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({}, "year"),
        ({"year": "2014", "day": "12"}, "month"),
        ({"year": "2014", "month": "2", "day": "30"}, "day"),
        ({"year": "2999"}, "year"),  # in the future
        ({"year": "1990"}, "year"),  # before the birth
        ({"year": "1995", "month": "6", "day": "10"}, "year"),  # five days before it
        ({"kind": "lottery", "year": "2014"}, "kind"),
    ],
)
def test_implausible_events_are_refused(client, cities, data, field):
    session = begin(client, cities["istanbul"])
    to_events(client, session)
    response = event(client, session, **data)
    assert response.status_code == 422
    assert field in response.context["form"].errors
    log = ActivityLog.objects.filter(event=EventType.FORM_INVALID).latest("pk")
    assert log.object_type == "astrology.rectify.events"


def test_events_are_capped(client, cities):
    session = begin(client, cities["istanbul"])
    to_events(client, session)
    for year in range(2000, 2000 + services.MAX_EVENTS):
        assert event(client, session, year=str(year)).status_code == 302
    assert event(client, session, year="2015").status_code == 422
    session.refresh_from_db()
    assert len(session.events) == services.MAX_EVENTS


def test_events_reach_the_result(client, cities):
    session = begin(client, cities["istanbul"])
    to_events(client, session)
    event(client, session, year="2014", month="3", day="12")
    # In the birth year itself: only the days after the birth count.
    event(client, session, kind="sibling_birth", year="1995")
    step(client, session, "to_questions")
    step(client, session, "finish")
    session.refresh_from_db()
    assert {e["key"] for e in session.report["evidence"]} == {"event:e1", "event:e2"}
    for entry in session.report["evidence"]:
        assert entry["kind"] == "event"
        assert entry["meta"]["hits"]
    html = client.get(url(session)).content.decode()
    assert "data-events" in html
    assert "Kardeşinin doğumu · 1995" in html


def test_event_explanation_names_the_technique(client, cities):
    session = begin(client, cities["istanbul"])
    to_events(client, session)
    event(client, session, year="2014", month="3")
    session.refresh_from_db()
    hit = {"technique": "transit", "body": "saturn", "target": "ic", "signs": ["scorpio"], "peak": 1.0}
    entry = {"key": "event:e1", "kind": "event", "meta": {"event": "move", "hits": [hit]}}
    assert rectify_views._reason(entry, "scorpio", session) == (
        "Taşınma (Mart 2014): Akrep yükselende transit Satürn dip noktana (IC) denk geliyor; bu Akrep lehine çalıştı."
    )
    assert rectify_views._reason(entry, "leo", session) == "Taşınma (Mart 2014) tarihi Aslan lehine çalıştı."
    phrases = {
        (
            "arc_angle",
            "saturn",
            "mc",
        ): "solar arc ile ilerleyen tepe noktan (MC) doğum haritandaki Satürn’le aynı eksene geliyor",
        ("arc_planet", "sun", "asc"): "solar arc ile ilerleyen Güneş’in yükselen–alçalan eksenine ulaşıyor",
        ("progressed_moon", "moon", "dsc"): "ilerletilmiş Ay alçalanına (DSC) denk geliyor",
    }
    for (technique, body, target), text in phrases.items():
        assert T.technique_phrase({"technique": technique, "body": body, "target": target}) == text


# --- access --------------------------------------------------------------------------


def test_someone_else_cannot_open_or_step_a_session(client, cities):
    session = begin(client, cities["istanbul"])
    other = Client(HTTP_USER_AGENT=BROWSER_UA)
    assert other.get(url(session)).status_code == 404
    assert other.post(url(session), {"action": "to_questions"}).status_code == 404
    session.refresh_from_db()
    assert session.status == RectificationStatus.STORY


@override_settings(COSMO_RATE_LIMITS={"rectify.start": ("1/h",)})
def test_start_is_rate_limited(client, cities):
    begin(client, cities["istanbul"])
    assert client.post(START, start_post(cities["istanbul"])).status_code == 429


@override_settings(COSMO_RATE_LIMITS={"rectify.step": ("1/h",)})
def test_steps_are_rate_limited(client, cities):
    session = begin(client, cities["istanbul"])
    assert step(client, session, "to_family").status_code == 302
    assert step(client, session, "back_to_story").status_code == 429

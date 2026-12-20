"""The finder's calibration report, its tuning in the admin and the rectify_calibrate command."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from cosmocritica.accounts.models import User
from cosmocritica.charts.models import Person
from cosmocritica.core.testing import person_fields
from cosmocritica.modules.astrology.engine import rectification as R
from cosmocritica.modules.astrology.models import (
    Rectification,
    RectificationStatus,
    RectificationTuning,
    TuningSource,
)
from cosmocritica.modules.astrology.rectify import calibration, services
from cosmocritica.modules.astrology.tests.test_rectify_flows import anchor, begin, step, to_questions, url

pytestmark = pytest.mark.django_db

REPORT_URL = reverse("admin:astrology_rectification_report")


@pytest.fixture
def owner_user():
    return User.objects.create_user("sahip@example.com", "x" * 12)


@pytest.fixture
def person(owner_user):
    return Person.objects.create(**person_fields(owner=owner_user))


@pytest.fixture
def admin_client():
    client = Client()
    client.force_login(User.objects.create_superuser("yonetici@example.com", "x" * 12))
    return client


def shares(*pairs) -> list[dict]:
    return [{"sign": sign, "p": p} for sign, p in pairs]


def entry(kind: str, key: str, shift: dict, **meta) -> dict:
    return {"key": key, "kind": kind, "meta": meta, "shift": shift, "contrast": None}


def trial(person, truth: str, signs: list, *, prior=None, evidence=(), answers=(), **fields) -> Rectification:
    report = {"signs": signs, "evidence": list(evidence)}
    if prior is not None:
        report["prior"] = prior
    return Rectification.objects.create(
        person=person,
        calibration=True,
        status=RectificationStatus.DONE,
        true_sign=truth,
        report=report,
        answers=list(answers),
        engine_version=fields.pop("engine_version", R.RECTIFICATION_VERSION),
        **fields,
    )


# --- figures -----------------------------------------------------------------------------


def test_accuracy_reliability_and_groups(person):
    prior = shares(("leo", 0.2), ("virgo", 0.1), ("aries", 0.05))
    # Right with 80 %, after a birth-story anchor told by the mother.
    trial(
        person,
        "leo",
        shares(("leo", 0.8), ("virgo", 0.15), ("aries", 0.05)),
        prior=prior,
        anchors=[{"key": "a1", "relation": "after", "mark": "ikindi_ezani", "teller": "mother"}],
        evidence=[entry("anchor", "anchor:a1", {"leo": 0.4}, anchor={"key": "a1", "teller": "mother"})],
    )
    # Wrong with 60 %, the truth second; questions only.
    trial(person, "virgo", shares(("leo", 0.6), ("virgo", 0.3), ("aries", 0.1)), prior=prior)
    # Wrong, the truth third; no prior stored (an older report).
    trial(person, "aries", shares(("leo", 0.5), ("virgo", 0.3), ("aries", 0.2)))

    items = calibration.trials()
    acc = calibration.accuracy(items)
    assert acc["n"] == 3
    assert acc["hit"] == 33
    assert acc["top3"] == 100
    assert acc["rank"] == 2.0
    assert acc["share"] == round(100 * (0.8 + 0.3 + 0.2) / 3)
    assert acc["gain_n"] == 2
    assert acc["gain"] == round(((-0.3219 - -2.3219) + (-1.737 - -3.3219)) / 2, 2)
    assert acc["prior_hit"] == 33  # "leo" first in the prior: right once
    assert acc["prior_share"] == round(100 * (0.2 + 0.1) / 2)

    bins = {row["label"]: row for row in calibration.reliability(items)}
    assert bins["%70–90"] == {"label": "%70–90", "n": 1, "said": 80, "right": 100}
    assert bins["%50–70"]["n"] == 2
    assert bins["%50–70"]["right"] == 0

    rows = {row["label"]: row for row in calibration.groups(items)}
    assert rows["Doğum hikâyesi var"]["n"] == 1
    assert rows["Doğum hikâyesi var"]["hit"] == 100
    assert rows["Yalnızca sorular"]["n"] == 2
    assert rows["Aile tarihi var"]["n"] == 0


def test_only_finished_trials_of_living_people_count(person, owner_user):
    trial(person, "leo", shares(("leo", 0.9)))
    trial(person, "leo", shares(("leo", 0.9)), engine_version="0.4.0")
    Rectification.objects.create(person=person, calibration=False, status=RectificationStatus.DONE)
    Rectification.objects.create(person=person, calibration=True, status=RectificationStatus.QUESTIONS)
    gone = Person.objects.create(**person_fields(owner=owner_user, deleted_at=timezone.now()))
    trial(gone, "leo", shares(("leo", 0.9)))
    assert len(calibration.trials()) == 2
    assert len(calibration.trials("0.4.0")) == 1
    assert dict(calibration.versions()) == {R.RECTIFICATION_VERSION: 1, "0.4.0": 1}


def test_question_effects_and_their_status(person, monkeypatch):
    monkeypatch.setattr(calibration, "MIN_ANSWERS", 2)

    def answered(question, option, shift):
        meta = {"question": question, "option": option}
        return entry("question", f"question:{question}", {"leo": shift}, **meta)

    for shift in (0.05, 0.03):  # helps
        trial(
            person,
            "leo",
            shares(("leo", 0.5)),
            answers=[
                {"question": "first_impression", "option": "fire"},
                {"question": "gaze", "option": "warm"},
                {"question": "build", "option": R.SKIP},
            ],
            evidence=[answered("first_impression", "fire", shift), answered("gaze", "warm", -0.04)],
        )
    trial(person, "leo", shares(("leo", 0.5)), answers=[{"question": "build", "option": R.SKIP}])
    rows = {
        row["key"]: row for row in calibration.question_effects(calibration.trials(), frozenset({"conflict"}))
    }
    assert rows["first_impression"]["status"] == "işe yarıyor"
    assert rows["first_impression"]["points"] == 4.0
    assert rows["first_impression"]["helped"] == 100
    assert rows["gaze"]["status"] == "yanıltıyor"
    assert rows["build"]["status"] == "çoğu bilmiyor"
    assert rows["build"]["skip"] == 100
    assert rows["conflict"]["status"] == "kapalı"
    assert rows["childhood"]["status"] == "az veri"


def test_source_effects(person):
    trial(
        person,
        "leo",
        shares(("leo", 0.7)),
        anchors=[{"key": "a1"}, {"key": "a2"}],
        ai={"accepted": ["a2"]},
        evidence=[
            entry("anchor", "anchor:a1", {"leo": 0.1}, anchor={"key": "a1", "teller": "mother"}),
            entry("anchor", "anchor:a2", {"leo": -0.02}, anchor={"key": "a2", "teller": "unsure"}),
            entry("family", "family:k1", {"leo": 0.01}, kin="father"),
            entry("event", "event:e1", {"leo": 0.0}, event="move"),
        ],
    )
    rows = {row["label"]: row for row in calibration.source_effects(calibration.trials())}
    assert rows["Doğum hikâyesi · anne anlattı"]["points"] == 10.0
    assert rows["Doğum hikâyesi · emin değil"]["helped"] == 0
    assert rows["Doğum hikâyesi · Claude önerisi"]["n"] == 1
    assert rows["Doğum hikâyesi · elle eklenen"]["n"] == 1
    assert rows["Aile · baba"]["points"] == 1.0
    assert rows["Hayat olayı · Taşınma"]["points"] == 0.0


def test_usage_counts_every_recent_session(person):
    now = timezone.now()
    Rectification.objects.create(person=person, status=RectificationStatus.STORY)
    Rectification.objects.create(
        person=person,
        status=RectificationStatus.DONE,
        applied_at=now,
        ai_consent_at=now,
        ai={"calls": {"story": 2, "explain": 1}, "usage": {"cost_usd": 0.051}},
    )
    trial(person, "leo", shares(("leo", 0.9)))
    old = Rectification.objects.create(person=person, status=RectificationStatus.DONE)
    Rectification.objects.filter(pk=old.pk).update(created_at=now - timezone.timedelta(days=40))
    assert calibration.usage(now) == {
        "started": 3,
        "finished": 2,
        "applied": 1,
        "trials": 1,
        "ai_on": 1,
        "ai_calls": 3,
        "ai_cost": 0.05,
        "days": 30,
    }


# --- the admin ---------------------------------------------------------------------------


def test_report_page(admin_client, person):
    html = admin_client.get(REPORT_URL).content.decode()
    assert "Henüz biten deneme oturumu yok" in html
    trial(
        person,
        "leo",
        shares(("leo", 0.8), ("virgo", 0.2)),
        prior=shares(("leo", 0.3), ("virgo", 0.7)),
        answers=[{"question": "first_impression", "option": "fire"}],
        evidence=[
            entry(
                "question",
                "question:first_impression",
                {"leo": 0.05},
                question="first_impression",
                option="fire",
            )
        ],
    )
    response = admin_client.get(REPORT_URL)
    assert response.status_code == 200
    html = response.content.decode()
    assert "data-rectify-report" in html
    assert "kalibrasyon raporu" in html
    assert "İlk izlenim" in html
    assert "Etkin ayar yok" in html
    assert "rectify_calibrate" in html
    assert R.RECTIFICATION_VERSION in html  # the version filter
    assert admin_client.get(REPORT_URL, {"surum": "0.1.0"}).status_code == 200

    # The sessions list links to it.
    changelist = admin_client.get(reverse("admin:astrology_rectification_changelist")).content.decode()
    assert "Kalibrasyon raporu" in changelist


def test_report_page_needs_the_admin(client, person):
    response = client.get(REPORT_URL)
    assert response.status_code == 302
    assert "/login/" in response["Location"]


def test_tuning_form_and_activation(admin_client):
    add = reverse("admin:astrology_rectificationtuning_add")
    response = admin_client.post(
        add,
        {
            "name": "Elle",
            "note": "",
            "w_anchor": "1.5",
            "w_family": "0",
            "w_event": "0.5",
            "w_question": "1",
            "disabled": ["gaze", "build"],
        },
    )
    assert response.status_code == 302, response.content.decode()[:3000]
    tuning = RectificationTuning.objects.get(name="Elle")
    assert tuning.weights == {"anchor": 1.5, "family": 0.0, "event": 0.5, "question": 1.0}
    assert tuning.disabled_questions == ["build", "gaze"]
    assert not tuning.is_active
    assert services.active_tuning().is_default

    other = RectificationTuning.objects.create(name="Eski", is_active=True)
    changelist = reverse("admin:astrology_rectificationtuning_changelist")
    admin_client.post(changelist, {"action": "activate_selected", "_selected_action": [tuning.pk]})
    tuning.refresh_from_db()
    other.refresh_from_db()
    assert tuning.is_active
    assert tuning.activated_at is not None
    assert not other.is_active
    active = services.active_tuning()
    assert active.weights["anchor"] == 1.5
    assert active.disabled == frozenset({"build", "gaze"})
    assert active.pk == tuning.pk

    admin_client.post(changelist, {"action": "deactivate_selected", "_selected_action": [tuning.pk]})
    assert services.active_tuning().is_default


def test_activating_a_thin_calibration_warns(admin_client):
    tuning = RectificationTuning.objects.create(
        name="Az", source=TuningSource.CALIBRATION, scores={"enough": False, "cv_gain": None}
    )
    change = admin_client.get(reverse("admin:astrology_rectificationtuning_change", args=[tuning.pk]))
    assert "Önerilmez: az veri" in change.content.decode()
    url = reverse("admin:astrology_rectificationtuning_activate_detail", args=[tuning.pk])
    response = admin_client.get(url, follow=True)
    assert "dikkatli kullanın" in response.content.decode()
    tuning.refresh_from_db()
    assert tuning.is_active


# --- the finder follows the active tuning -----------------------------------------------


def test_disabled_questions_are_not_asked_and_weights_are_used(client, cities):
    session = begin(client, cities["istanbul"])
    to_questions(client, session)
    first = services.workspace(session).pick().question.key
    RectificationTuning.objects.create(
        name="Elle", is_active=True, weights={"question": 0.5}, disabled_questions=[first, "no-such-question"]
    )
    ws = services.workspace(session)
    assert ws.tuning.disabled == frozenset({first})
    assert ws.pick().question.key != first

    services.answer(session, ws.pick().question.key, ws.pick().question.options[0].key)
    ws = services.workspace(session)
    assert [e.weight for e in ws.evidence] == [0.5]
    assert [e.weight for e in ws.raw_evidence] == [1.0]
    step(client, session, "finish")
    session.refresh_from_db()
    assert session.report["weights"]["question"] == 0.5
    assert session.report["tuning"] == RectificationTuning.objects.get().pk
    assert {s["sign"] for s in session.report["prior"]} == {s["sign"] for s in session.report["signs"]}


# --- the command -------------------------------------------------------------------------


def test_command_without_trials():
    with pytest.raises(CommandError, match="No finished trial session"):
        call_command("rectify_calibrate", stdout=StringIO())


def test_command_fits_and_saves_inactive(client, cities):
    for clock in ("14:00", "06:30"):
        session = begin(client, cities["istanbul"], time_accuracy="exact", birth_time=clock)
        anchor(client, session, relation="around", mark="clock", clock=clock)
        to_questions(client, session)
        client.get(url(session))
        session.refresh_from_db()
        assert session.status == RectificationStatus.DONE

    out = StringIO()
    call_command("rectify_calibrate", "--dry-run", stdout=out)
    assert "Dry run" in out.getvalue()
    assert not RectificationTuning.objects.exists()

    out = StringIO()
    call_command("rectify_calibrate", "--min-sessions", "1", "--folds", "2", stdout=out)
    tuning = RectificationTuning.objects.get()
    assert not tuning.is_active
    assert tuning.source == TuningSource.CALIBRATION
    assert tuning.sessions == 2
    assert set(tuning.weights) == set(R.tuning.KINDS)
    assert tuning.scores["start"] >= tuning.scores["prior"]  # the anchors help
    assert tuning.scores["fitted"] >= tuning.scores["start"]
    assert tuning.scores["folds"] == 2
    assert f"#{tuning.pk}" in out.getvalue()
    assert services.active_tuning().is_default  # nothing changes until it is activated

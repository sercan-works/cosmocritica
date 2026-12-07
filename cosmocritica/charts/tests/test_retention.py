"""Retention: purging soft-deleted and unclaimed people/charts, pruning the activity log."""

from __future__ import annotations

from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType, Visitor
from cosmocritica.activity.retention import prune_activity
from cosmocritica.charts.models import Chart, ChartMember, Person
from cosmocritica.charts.retention import purge_deleted, purge_unclaimed
from cosmocritica.core.testing import person_fields
from cosmocritica.modules.humandesign.models import PersonDesign
from cosmocritica.modules.humandesign.tests.test_flows import personal_post

pytestmark = pytest.mark.django_db


def ago(days: int):
    return timezone.now() - timedelta(days=days)


@pytest.fixture
def chart(client, cities) -> Chart:
    response = client.post(
        reverse("humandesign:personal-create"), personal_post(cities["izmir"], name="Ayşe")
    )
    assert response.status_code == 302
    return Chart.objects.get()


def soft_delete(days: int) -> None:
    Chart.objects.update(deleted_at=ago(days))
    Person.objects.update(deleted_at=ago(days))


def test_soft_deleted_rows_are_purged_after_the_period(chart):
    soft_delete(29)
    assert purge_deleted() == {"charts": 0, "people": 0, "skipped_people": 0}
    soft_delete(31)
    assert purge_deleted(dry_run=True) == {"charts": 1, "people": 1, "skipped_people": 0}
    assert Chart.objects.exists()

    assert purge_deleted() == {"charts": 1, "people": 1, "skipped_people": 0}
    assert not Chart.objects.exists()
    assert not Person.objects.exists()
    assert not PersonDesign.objects.exists()
    created = ActivityLog.objects.get(event=EventType.CHART_CREATED)
    assert (created.chart_id, created.person_id, created.metadata) == (None, None, {})


def test_person_still_in_a_live_chart_is_kept(chart):
    person = Person.objects.get()
    other = Chart.objects.create(module="humandesign", kind="personal", title="Kopya", visitor=chart.visitor)
    ChartMember.objects.create(chart=other, person=person, role="self", order=0)
    Chart.objects.filter(pk=chart.pk).update(deleted_at=ago(40))
    Person.objects.update(deleted_at=ago(40))
    assert purge_deleted() == {"charts": 1, "people": 0, "skipped_people": 1}
    assert Person.objects.filter(pk=person.pk).exists()


def test_unclaimed_rows_go_after_the_visitor_stops_coming(chart):
    owned = Person.objects.create(
        **person_fields(name="Üye", owner=User.objects.create_user("uye@example.com", "x" * 12))
    )
    assert purge_unclaimed() == {"charts": 0, "people": 0, "skipped_people": 0}
    Visitor.objects.update(last_seen_at=ago(400))
    assert purge_unclaimed() == {"charts": 1, "people": 1, "skipped_people": 0}
    assert list(Person.objects.all()) == [owned]


def test_prune_activity_removes_old_logs_and_bare_visitors(chart):
    ActivityLog.objects.update(created_at=ago(800))
    Visitor.objects.update(last_seen_at=ago(800))
    # The visitor still has a person, so it stays until purge_unclaimed has run.
    logs = ActivityLog.objects.count()
    assert prune_activity() == {"activity": logs, "visitors": 0}
    assert not ActivityLog.objects.exists()
    purge_unclaimed()
    assert prune_activity() == {"activity": 0, "visitors": 1}
    assert not Visitor.objects.exists()


def test_commands_report_counts(chart):
    soft_delete(31)
    out = StringIO()
    call_command("purge_deleted", "--dry-run", stdout=out)
    assert "Harita silinecek: 1 · kişi silinecek: 1" in out.getvalue()
    call_command("purge_unclaimed", "--days", "0", stdout=out)
    assert "Harita silindi: 1" in out.getvalue()
    call_command("prune_activity", "--days", "0", "--dry-run", stdout=out)
    assert "Aktivite kaydı silinecek:" in out.getvalue()

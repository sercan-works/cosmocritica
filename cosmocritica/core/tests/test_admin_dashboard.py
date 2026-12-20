"""The owner's admin: dashboard, person/visitor/activity pages."""

from __future__ import annotations

import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory
from django.urls import reverse

from cosmocritica.accounts.models import User
from cosmocritica.activity.models import ActivityLog, EventType, Visitor
from cosmocritica.charts.models import Chart, Person
from cosmocritica.core.admin_dashboard import CACHE_KEY, build_dashboard, dashboard_callback
from cosmocritica.modules.humandesign.tests.test_flows import personal_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner():
    client = Client()
    client.force_login(User.objects.create_superuser("sahip@example.com", "x" * 12))
    return client


@pytest.fixture
def charts(client, cities):
    """Two anonymous personal charts and a knowledge-base search, made through the real views."""
    for name, city in (("Ayşe", "izmir"), ("Mehmet", "istanbul")):
        response = client.post(reverse("humandesign:personal-create"), personal_post(cities[city], name=name))
        assert response.status_code == 302
    client.get(reverse("humandesign:kb-search"), {"q": "güç"})
    return list(Chart.objects.order_by("pk"))


def test_dashboard_shows_people_activity_and_distributions(owner, charts):
    html = owner.get(reverse("admin:index")).content.decode()
    for text in (
        "Ayşe",
        "Mehmet",
        "İzmir, Türkiye",
        "Harita oluşturdu",
        "tip dağılımı",
        "Kişisel harita",
        "güç",
    ):
        assert text in html, text
    assert reverse("admin:charts_person_change", args=[Person.objects.get(name="Ayşe").pk]) in html
    assert 'data-type="bar"' in html


def test_dashboard_query_budget_and_cache(charts, django_assert_max_num_queries, django_assert_num_queries):
    cache.delete(CACHE_KEY)
    # Budget: 15 for core and the HD/astrology panels, plus 3 for tarot's (spreads, cards, AI).
    with django_assert_max_num_queries(18):
        data = build_dashboard()
    assert data["kpis"][0]["value"] == 2
    request = RequestFactory().get("/")
    dashboard_callback(request, {})
    with django_assert_num_queries(0):
        assert dashboard_callback(request, {})["dashboard"]["kpis"][1]["value"] == 2


def test_empty_dashboard_renders(owner):
    response = owner.get(reverse("admin:index"))
    assert response.status_code == 200
    assert "Henüz veri yok." in response.content.decode()


def test_admin_loads_theme_and_bodygraph_styles(owner):
    html = owner.get(reverse("admin:index")).content.decode()
    assert "/tema/" in html
    assert "dist/admin.css" in html


def test_person_page_has_bodygraph_and_timeline(owner, charts):
    person = Person.objects.get(name="Ayşe")
    html = owner.get(reverse("admin:charts_person_change", args=[person.pk])).content.decode()
    assert 'class="bodygraph' in html
    assert "cc-admin-timeline" in html
    assert str(EventType.CHART_CREATED.label) in html
    assert str(EventType.PAGE_VIEW.label) not in html.split("cc-admin-timeline", 1)[1].split("</ol>", 1)[0]


def test_visitor_page_has_timeline_and_people(owner, charts):
    visitor = Visitor.objects.get()
    html = owner.get(reverse("admin:activity_visitor_change", args=[visitor.pk])).content.decode()
    assert "cc-admin-timeline" in html
    assert f"?visitor__id__exact={visitor.pk}" in html
    assert str(EventType.KB_SEARCH.label) in html


def test_activity_log_detail_shows_metadata(owner, charts):
    log = ActivityLog.objects.filter(event=EventType.KB_SEARCH).get()
    html = owner.get(reverse("admin:activity_activitylog_change", args=[log.pk])).content.decode()
    assert "&quot;q&quot;: &quot;güç&quot;" in html
    assert owner.get(reverse("admin:activity_activitylog_changelist")).status_code == 200

import uuid

import pytest
from django.core.management import call_command

from cosmocritica.activity.models import ActivityLog, EventType
from cosmocritica.core.markdown import render_markdown
from cosmocritica.core.testing import make_request
from cosmocritica.legal.models import KIND_SLUGS, ConsentRecord, ConsentSource, DocumentKind, LegalDocument
from cosmocritica.legal.services import current_document, record_consent

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded():
    call_command("seed_legal", verbosity=0)


def test_seed_creates_every_kind_once(seeded):
    assert set(LegalDocument.objects.values_list("kind", flat=True)) == set(DocumentKind.values)
    call_command("seed_legal", verbosity=0)
    assert LegalDocument.objects.count() == len(DocumentKind.values)
    assert all(doc.is_draft and doc.is_current and doc.body_html for doc in LegalDocument.objects.all())


@pytest.mark.parametrize("slug", sorted(KIND_SLUGS.values()))
def test_every_document_page_renders(client, seeded, slug):
    response = client.get(f"/kvkk/{slug}/")
    assert response.status_code == 200
    assert "taslaktır" in response.content.decode()


def test_unknown_document_is_404(client, seeded):
    assert client.get("/kvkk/yok/").status_code == 404


def test_new_current_version_replaces_old(seeded):
    old = current_document(DocumentKind.TERMS)
    new = LegalDocument.objects.create(
        kind=DocumentKind.TERMS, version=2, title="Koşullar v2", body_md="Yeni", is_current=True
    )
    old.refresh_from_db()
    assert not old.is_current
    assert current_document(DocumentKind.TERMS) == new  # cache invalidated on save


def test_consent_is_recorded_versioned_and_append_only(seeded):
    request = make_request(visitor_id=uuid.uuid4())
    record = record_consent(request, DocumentKind.MARKETING_CONSENT, source=ConsentSource.SIGNUP)
    assert record.kind == DocumentKind.MARKETING_CONSENT
    assert record.document.version == 1
    assert record.visitor_id == request.visitor_id
    log = ActivityLog.objects.get(event=EventType.CONSENT_GIVEN)
    assert log.object_key == "marketing_consent:v1"
    with pytest.raises(ValueError, match="append-only"):
        record.save()
    withdrawn = record_consent(
        request, DocumentKind.MARKETING_CONSENT, granted=False, source=ConsentSource.PANEL
    )
    assert ConsentRecord.objects.count() == 2
    assert not withdrawn.granted


def test_consent_without_document_is_skipped():
    assert record_consent(make_request(), DocumentKind.TERMS, source=ConsentSource.SIGNUP) is None


def test_markdown_is_sanitised():
    html = render_markdown(
        "**kalın** <script>alert(1)</script> [x](javascript:alert(1)) [y](https://ornek.com)"
    )
    assert "<strong>kalın</strong>" in html
    assert "<script" not in html
    assert 'href="javascript' not in html  # left as inert text, never a link
    assert 'href="https://ornek.com"' in html
    table = render_markdown("| a | b |\n|---|---|\n| 1 | 2 |")
    assert "<table>" in table

from __future__ import annotations

import logging

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.activity.visitors import ensure_visitor
from cosmocritica.core.ip import get_client_ip

from .models import ConsentRecord, ConsentSource, DocumentKind, LegalDocument

logger = logging.getLogger(__name__)
CACHE_KEY = "legal:current:v1:{kind}"


def current_document(kind: str) -> LegalDocument | None:
    key = CACHE_KEY.format(kind=kind)
    doc_id = cache.get(key)
    if doc_id is None:
        doc = LegalDocument.objects.filter(kind=kind, is_current=True).first()
        cache.set(key, doc.pk if doc else 0, 600)
        return doc
    return LegalDocument.objects.filter(pk=doc_id).first() if doc_id else None


def record_consent(
    request,
    kind: DocumentKind | str,
    *,
    granted: bool = True,
    source: ConsentSource | str,
    person=None,
    metadata: dict | None = None,
    user=None,
) -> ConsentRecord | None:
    """Store which version of which text this browser/account accepted (or withdrew).

    ``user`` overrides ``request.user`` (during signup, before the login happens).
    """
    doc = current_document(str(kind))
    if doc is None:
        logger.warning("No current legal document of kind %s; consent not recorded", kind)
        return None
    if user is None and request.user.is_authenticated:
        user = request.user
    visitor = ensure_visitor(request)
    record = ConsentRecord.objects.create(
        document=doc,
        granted=granted,
        source=str(source),
        visitor_id=visitor.pk if visitor else None,
        user=user,
        person=person,
        ip=get_client_ip(request) or None,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:512],
        metadata=metadata or {},
    )
    log_event(
        request,
        EventType.CONSENT_GIVEN if granted else EventType.CONSENT_WITHDRAWN,
        user=user,
        person=person,
        object_type="legal",
        object_key=f"{doc.kind}:v{doc.version}",
        metadata={"source": str(source)},
    )
    return record


@receiver(post_save, sender=LegalDocument)
@receiver(post_delete, sender=LegalDocument)
def _invalidate(instance, **kwargs) -> None:
    cache.delete(CACHE_KEY.format(kind=instance.kind))

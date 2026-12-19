"""Keep the reading texts' rows in step with ``kb_keys``: one ``AstroText`` per key.

Runs after every ``migrate`` (and from ``seed_astro_kb``). Creates missing rows with
generated Turkish titles ("Güneş · Koç burcunda") and keeps the structural columns
right. It never touches texts: titles and bodies written in the admin or seeded
from YAML are left alone.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext as _
from modeltranslation.utils import build_localized_fieldname

from . import kb_keys as K
from . import labels as L
from .models import AstroText, TextKind

STRUCTURAL = ("kind", "body", "sign", "house", "order")

logger = logging.getLogger(__name__)


@dataclass
class SyncReport:
    created: int = 0
    updated: int = 0

    def __str__(self) -> str:
        if not (self.created or self.updated):
            return "değişiklik yok"
        return f"yeni {self.created}, güncellenen {self.updated}"


def in_sign_title(body: str, sign: str) -> str:
    return _("%(body)s · %(sign)s burcunda") % {
        "body": L.label(L.TEXT_BODIES, body),
        "sign": L.label(L.SIGNS, sign),
    }


def in_house_title(body: str, house: int) -> str:
    return _("%(body)s · %(house)s. evde") % {"body": L.label(L.TEXT_BODIES, body), "house": house}


def row_for(key: str) -> tuple[dict, str]:
    """``(structural fields, title)`` for one key of :func:`kb_keys.all_keys`."""
    kind, *parts = key.split(":")
    fields = {"kind": kind, "body": "", "sign": "", "house": None}
    if kind == TextKind.SIGN:
        fields["sign"] = parts[0]
        title = L.label(L.SIGNS, parts[0])
    elif kind == TextKind.BODY:
        fields["body"] = parts[0]
        title = L.label(L.TEXT_BODIES, parts[0])
    elif kind == TextKind.HOUSE:
        fields["house"] = int(parts[0])
        title = _("%(n)s. ev") % {"n": parts[0]}
    elif kind == TextKind.ELEMENT:
        title = L.label(L.ELEMENTS, parts[0])
    elif kind == TextKind.MODALITY:
        title = L.label(L.MODALITIES, parts[0])
    elif kind == TextKind.IN_SIGN:
        fields["body"], fields["sign"] = parts
        title = in_sign_title(*parts)
    elif kind == TextKind.IN_HOUSE:
        fields["body"], fields["house"] = parts[0], int(parts[1])
        title = in_house_title(parts[0], int(parts[1]))
    else:  # pragma: no cover - kb_keys builds every key
        raise ValueError(key)
    return fields, title


@transaction.atomic
def sync_structure() -> SyncReport:
    report = SyncReport()
    title_field = build_localized_fieldname("title", settings.MODELTRANSLATION_DEFAULT_LANGUAGE)
    existing = {obj.key: obj for obj in AstroText.objects.all()}
    create, update = [], []
    with translation.override(settings.LANGUAGE_CODE):
        for order, key in enumerate(K.all_keys()):
            fields, title = row_for(key)
            fields["order"] = order
            obj = existing.get(key)
            if obj is None:
                create.append(AstroText(key=key, title=title, **{title_field: title}, **fields))
                continue
            if any(getattr(obj, name) != fields[name] for name in STRUCTURAL):
                for name in STRUCTURAL:
                    setattr(obj, name, fields[name])
                update.append(obj)
    AstroText.objects.bulk_create(create)
    AstroText.objects.bulk_update(update, list(STRUCTURAL))
    report.created, report.updated = len(create), len(update)
    return report


def on_post_migrate(sender, app_config=None, using="default", **kwargs) -> None:
    if app_config is None or app_config.label != "astrology":
        return
    from .kb_content import seed_content

    sync_structure()
    report = seed_content()
    for problem in report.errors + [f"atlandı (editör değiştirmiş): {c}" for c in report.conflicts]:
        logger.warning("Astroloji yorum metni: %s", problem)

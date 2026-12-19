"""Keep the tarot rows in step with the engine: one ``TarotCard`` per card, one ``TarotText`` per key.

Runs after every ``migrate`` (and from ``seed_tarot_kb``). Creates missing rows with
generated Turkish titles ("Kupa Ası", "Kupa Ası · Aşk ve ilişkiler · Ters") and keeps the
structural columns right. It never touches texts written in the admin or seeded from YAML.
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
from .engine import CARDS
from .models import TarotCard, TarotText, TextKind

CARD_STRUCTURAL = ("slug", "arcana", "suit", "number", "element", "astro", "order")
TEXT_STRUCTURAL = ("kind", "card", "topic", "orientation", "spread", "position", "order")

logger = logging.getLogger(__name__)


@dataclass
class SyncReport:
    created: int = 0
    updated: int = 0

    def __str__(self) -> str:
        if not (self.created or self.updated):
            return "değişiklik yok"
        return f"yeni {self.created}, güncellenen {self.updated}"


def card_row(key: str) -> dict:
    c = CARDS[key]
    return {
        "slug": L.card_slug(key),
        "arcana": c.arcana,
        "suit": c.suit,
        "number": c.number,
        "element": c.element,
        "astro": c.astro,
        "order": c.order,
    }


def text_row(key: str) -> tuple[dict, str]:
    """``(structural fields, title)`` for one key of :func:`kb_keys.text_keys`."""
    kind, *parts = key.split(":", 3 if key.startswith(K.READING) else 2)
    fields = {"kind": kind, "card": "", "topic": "", "orientation": "", "spread": "", "position": ""}
    if kind == TextKind.READING:
        fields["card"], fields["topic"], fields["orientation"] = parts
        title = _("%(card)s · %(topic)s · %(orientation)s") % {
            "card": L.card_name(parts[0]),
            "topic": L.label(L.TOPICS, parts[1]),
            "orientation": L.label(L.ORIENTATIONS, parts[2]),
        }
    elif kind == TextKind.SPREAD:
        fields["spread"] = parts[0]
        title = L.label(L.SPREADS, parts[0])
    elif kind == TextKind.POSITION:
        fields["spread"], fields["position"] = parts
        title = _("%(spread)s · %(position)s") % {
            "spread": L.label(L.SPREADS, parts[0]),
            "position": L.position_name(*parts),
        }
    elif kind == TextKind.PATTERN:
        title = _("Desen · %(pattern)s") % {"pattern": L.pattern_title(":".join(parts))}
    else:  # pragma: no cover - kb_keys builds every key
        raise ValueError(key)
    return fields, title


def _sync(model, keys, row, structural, report: SyncReport, title_field: str) -> None:
    existing = {obj.key: obj for obj in model.objects.all()}
    create, update = [], []
    for order, key in enumerate(keys):
        fields, title = row(key)
        fields.setdefault("order", order)
        obj = existing.get(key)
        if obj is None:
            create.append(model(key=key, title=title, **{title_field: title}, **fields))
            continue
        if any(getattr(obj, name) != fields[name] for name in structural):
            for name in structural:
                setattr(obj, name, fields[name])
            update.append(obj)
    model.objects.bulk_create(create)
    model.objects.bulk_update(update, list(structural))
    report.created += len(create)
    report.updated += len(update)


@transaction.atomic
def sync_structure() -> SyncReport:
    report = SyncReport()
    title_field = build_localized_fieldname("title", settings.MODELTRANSLATION_DEFAULT_LANGUAGE)
    with translation.override(settings.LANGUAGE_CODE):
        _sync(
            TarotCard,
            K.card_keys(),
            lambda key: (card_row(key), L.card_name(key)),
            CARD_STRUCTURAL,
            report,
            title_field,
        )
        _sync(TarotText, K.text_keys(), text_row, TEXT_STRUCTURAL, report, title_field)
    return report


def on_post_migrate(sender, app_config=None, using="default", **kwargs) -> None:
    if app_config is None or app_config.label != "tarot":
        return
    from .kb_content import seed_content

    sync_structure()
    report = seed_content()
    for problem in report.errors + [f"atlandı (editör değiştirmiş): {c}" for c in report.conflicts]:
        logger.warning("Tarot metni: %s", problem)

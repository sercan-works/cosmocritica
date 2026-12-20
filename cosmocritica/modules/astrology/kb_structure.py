"""Keep the reading texts' rows in step with ``kb_keys``: one ``AstroText`` per key.

Runs after every ``migrate`` (and from ``seed_astro_kb``). Creates missing rows with
generated Turkish titles ("Güneş · Koç burcunda", "Güneş – Ay · uyumlu açı") and keeps the structural columns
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

STRUCTURAL = ("kind", "body", "sign", "house", "other", "tone", "order")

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


def pair_title(a: str, b: str, tone: str) -> str:
    return _("%(a)s – %(b)s · %(tone)s") % {
        "a": L.label(L.TEXT_BODIES, a),
        "b": L.label(L.TEXT_BODIES, b),
        "tone": L.label(L.PAIR_TONES, tone),
    }


def money_row(part: str, value: str) -> tuple[dict, str]:
    """Structural fields and title of a ``money:<part>:<value>`` key."""
    if part == "sign":
        sign = L.label(L.SIGNS, value)
        return {"sign": value}, _("Para · 2. ev %(sign)s burcunda") % {"sign": sign}
    if part == "ruler":
        return {"house": int(value)}, _("Para · 2. evin yöneticisi %(n)s. evde") % {"n": value}
    if part == "jupiter":
        title = _("Para · %(body)s %(n)s. evde") % {"body": L.label(L.TEXT_BODIES, "jupiter"), "n": value}
        return {"body": "jupiter", "house": int(value)}, title
    if part == "planet":
        title = _("Para · %(body)s 2. evde") % {"body": L.label(L.TEXT_BODIES, value)}
        return {"body": value, "house": 2}, title
    raise ValueError(part)  # pragma: no cover - kb_keys builds every key


def syn_pair_title(a: str, b: str, tone: str) -> str:
    return _("Sinastri · %(a)s – %(b)s · %(tone)s") % {
        "a": L.label(L.TEXT_BODIES, a),
        "b": L.label(L.TEXT_BODIES, b),
        "tone": L.label(L.PAIR_TONES, tone),
    }


def syn_house_title(body: str, house: int) -> str:
    return _("Sinastri · %(body)s öbürünün %(n)s. evinde") % {
        "body": L.label(L.TEXT_BODIES, body),
        "n": house,
    }


def syn_area_title(area: str, band: str) -> str:
    return _("Sinastri · %(area)s · %(band)s") % {
        "area": L.label(L.AREAS, area),
        "band": L.label(L.AREA_BANDS, band).lower(),
    }


def syn_all_title(band: str) -> str:
    return _("Sinastri · genel · %(band)s") % {"band": L.label(L.HARMONY_BANDS, band).lower()}


def tr_pair_title(body: str, target: str, tone: str) -> str:
    return _("Transit · %(a)s → doğum haritasında %(b)s · %(tone)s") % {
        "a": L.label(L.TEXT_BODIES, body),
        "b": L.label(L.TEXT_BODIES, target),
        "tone": L.label(L.PAIR_TONES, tone),
    }


def sky_row(parts: list[str]) -> tuple[dict, str]:
    """Structural fields and title of a ``sky:<phase>`` or ``sky:<direction>:<body>`` key."""
    if len(parts) == 1:
        return {}, _("Gökyüzü · %(phase)s") % {"phase": L.label(L.PHASES, parts[0])}
    direction, body = parts
    title = _("Gökyüzü · %(body)s %(station)s") % {
        "body": L.label(L.TEXT_BODIES, body),
        "station": L.label(L.STATIONS, direction),
    }
    return {"body": body}, title


def row_for(key: str) -> tuple[dict, str]:
    """``(structural fields, title)`` for one key of :func:`kb_keys.all_keys`."""
    kind, *parts = key.split(":")
    fields = {"kind": kind, "body": "", "sign": "", "house": None, "other": "", "tone": ""}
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
    elif kind == TextKind.ASPECT:
        title = L.label(L.ASPECTS, parts[0])
    elif kind == TextKind.PAIR:
        fields["body"], fields["other"], fields["tone"] = parts
        title = pair_title(*parts)
    elif kind == TextKind.MONEY:
        extra, title = money_row(*parts)
        fields.update(extra)
    elif kind == TextKind.SYN_PAIR:
        fields["body"], fields["other"], fields["tone"] = parts
        title = syn_pair_title(*parts)
    elif kind == TextKind.SYN_HOUSE:
        fields["body"], fields["house"] = parts[0], int(parts[1])
        title = syn_house_title(parts[0], int(parts[1]))
    elif kind == TextKind.SYN_AREA:
        title = syn_area_title(*parts)
    elif kind == TextKind.SYN_ALL:
        title = syn_all_title(*parts)
    elif kind == TextKind.TR_PAIR:
        fields["body"], fields["other"], fields["tone"] = parts
        title = tr_pair_title(*parts)
    elif kind == TextKind.TR_SIGN:
        fields["body"], fields["sign"] = parts
        title = _("Transit · %(body)s %(sign)s burcunda") % {
            "body": L.label(L.TEXT_BODIES, parts[0]),
            "sign": L.label(L.SIGNS, parts[1]),
        }
    elif kind == TextKind.TR_HOUSE:
        fields["body"], fields["house"] = parts[0], int(parts[1])
        title = _("Transit · %(body)s %(n)s. evinizde") % {
            "body": L.label(L.TEXT_BODIES, parts[0]),
            "n": parts[1],
        }
    elif kind == TextKind.SKY:
        extra, title = sky_row(parts)
        fields.update(extra)
    elif kind == TextKind.DAY:
        title = _("Günün tonu · %(band)s") % {"band": L.label(L.DAY_TONES, parts[0]).lower()}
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

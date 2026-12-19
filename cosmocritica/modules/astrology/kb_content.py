"""Original Turkish reading texts (``kb_data/*.yaml``) → ``AstroText`` rows, without overwriting editors.

``basics.yaml`` holds the signs, bodies, houses, elements and modalities; every other
file holds one body's texts in the signs and in the houses::

    body: sun
    status: review          # given to each entry on its first seed (default: review)
    signs:
      aries: {keynote: …, summary: …}
    houses:
      1: {keynote: …, summary: …}

Ownership works as in the Human Design KB (see ``cosmocritica.kb.seeding``): once an
editor changes a row in the admin, the seed skips it and reports a conflict unless
``force`` is given. The status is set once, when a row first gets text.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from django.db import transaction
from django.utils import timezone, translation

from cosmocritica.kb.models import KBStatus
from cosmocritica.kb.seeding import lang, text_fields, text_hash

from . import kb_keys as K
from .models import AstroText

DATA_DIR = Path(__file__).with_name("kb_data")
DEFAULT_STATUS = KBStatus.REVIEW
#: Group name in basics.yaml → key builder.
BASIC_GROUPS = {
    "signs": K.sign_key,
    "bodies": K.body_key,
    "houses": K.house_key,
    "elements": K.element_key,
    "modalities": K.modality_key,
}
#: What the reading shows of every row.
REQUIRED = ("keynote", "summary")


@dataclass
class ContentReport:
    updated: int = 0
    unchanged: int = 0
    conflicts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        parts = [f"güncellenen {self.updated}", f"değişmeyen {self.unchanged}"]
        if self.conflicts:
            parts.append(f"editörün değiştirdiği için atlanan {len(self.conflicts)}")
        if self.errors:
            parts.append(f"hata {len(self.errors)}")
        return ", ".join(parts)


# --- loading -----------------------------------------------------------------------------


def _entries(raw: dict, group: str, build, status: str) -> dict[str, dict]:
    return {build(k): {"status": status, **(v or {})} for k, v in (raw.get(group) or {}).items()}


def load_data(data_dir: Path = DATA_DIR) -> tuple[dict[str, dict], list[str]]:
    """``({key: values}, errors)`` from every YAML file."""
    data: dict[str, dict] = {}
    errors: list[str] = []
    for path in sorted(data_dir.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        status = raw.get("status", DEFAULT_STATUS)
        body = raw.get("body")
        if body is None:
            groups = {g: _entries(raw, g, build, status) for g, build in BASIC_GROUPS.items()}
        else:
            groups = {
                "signs": _entries(raw, "signs", lambda s, b=body: K.in_sign_key(b, s), status),
                "houses": _entries(raw, "houses", lambda h, b=body: K.in_house_key(b, h), status),
            }
        for entries in groups.values():
            for key, values in entries.items():
                if key in data:
                    errors.append(f"{path.name}: “{key}” başka bir dosyada da var")
                data[key] = values
    return data, errors


def validate(key: str, values: dict, known: set[str], fields: tuple[str, ...]) -> list[str]:
    if key not in known:
        return [f"{key}: böyle bir anahtar yok"]
    errors = [f"{key}: bilinmeyen alan “{name}”" for name in values if name not in {*fields, "status"}]
    if values.get("status") not in KBStatus.values:
        errors.append(f"{key}: geçersiz durum “{values.get('status')}”")
    errors += [
        f"{key}: “{name}” metin olmalı"
        for name in fields
        if name in values and not isinstance(values[name], str)
    ]
    return errors


# --- seeding -----------------------------------------------------------------------------


def _has_text(obj, fields: tuple[str, ...]) -> bool:
    return any(getattr(obj, f"{f}_{lang()}") for f in fields if f != "title")


def _apply(obj, values: dict, fields: tuple[str, ...], force: bool, report: ContentReport) -> bool:
    """Write ``values`` onto ``obj``; True when the row changed."""
    current = text_hash(obj, fields)
    seeded = bool(obj.source_hash)
    had_text = _has_text(obj, fields)
    if not force and (current != obj.source_hash if seeded else had_text):
        report.conflicts.append(obj.key)
        return False
    for name in fields:
        if name in values:
            value = values[name].strip()
            setattr(obj, name, value)
            setattr(obj, f"{name}_{lang()}", value)
    new = text_hash(obj, fields)
    first_text = not had_text and _has_text(obj, fields)
    status_changed = False
    if (not seeded or first_text) and obj.status != values["status"]:
        obj.status, status_changed = values["status"], True
    if new == current and seeded and not status_changed:
        report.unchanged += 1
        return False
    obj.source_hash = new
    report.updated += 1
    return True


def seed_content(*, force: bool = False, data_dir: Path = DATA_DIR) -> ContentReport:
    # The plain field names write the active language's column: pin it to the default.
    with translation.override(lang()), transaction.atomic():
        return _seed(force, data_dir)


def _seed(force: bool, data_dir: Path) -> ContentReport:
    data, errors = load_data(data_dir)
    report = ContentReport(errors=errors)
    fields = text_fields(AstroText)
    known = set(K.all_keys())
    rows = {o.key: o for o in AstroText.objects.filter(key__in=list(data))}
    dirty = []
    for key, values in data.items():
        problems = validate(key, values, known, fields)
        if problems:
            report.errors.extend(problems)
            continue
        obj = rows.get(key)
        if obj is None:
            report.errors.append(f"{key}: satır yok (önce yapı eşitlenmeli)")
            continue
        if _apply(obj, values, fields, force, report):
            dirty.append(obj)
    if dirty:
        now = timezone.now()
        for obj in dirty:
            obj.updated_at = now
        columns = [*fields, *(f"{f}_{lang()}" for f in fields), "status", "source_hash", "updated_at"]
        AstroText.objects.bulk_update(dirty, columns, batch_size=200)
    return report


# --- coverage ----------------------------------------------------------------------------


def coverage(data_dir: Path = DATA_DIR) -> dict[str, tuple[int, int]]:
    """``{kind: (written in YAML, total keys)}``: how much of the catalogue the files cover."""
    data, _errors = load_data(data_dir)
    total = Counter(key.split(":")[0] for key in K.all_keys())
    written = Counter(
        key.split(":")[0] for key, values in data.items() if all(values.get(f) for f in REQUIRED)
    )
    return {kind: (written.get(kind, 0), n) for kind, n in total.items()}

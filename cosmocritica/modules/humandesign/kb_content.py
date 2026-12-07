"""Original Turkish knowledge-base texts (``kb_data/*.yaml``) → database, without overwriting editors.

Every YAML file holds one section::

    section: center
    status: review          # status given to each entry on its first seed (default: review)
    entries:
      sacral:
        title: Sakral
        keynote: …
        body_md: |
          …

Gates may carry ``lines: {1: {…}, …}`` and variables ``options: {appetite: {…}}``.

**Who owns a row's text.** After writing an entry the seed stores ``source_hash``, a hash
of the row's texts. If the texts no longer match it on a later run, an editor changed
them in the admin, and the seed skips the row and reports a conflict (``force`` overrides).
A row that was never seeded counts as edited only if it has text beyond its structural
title. The seed sets the status once, when a row first gets text beyond its title (so a
cross seeded with a generated title still gets its status with its first real text);
after that the status belongs to the editors.

Incarnation crosses and their families get Turkish titles generated from
:data:`labels.CROSS_FAMILY_NAMES` unless a YAML file names them.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from django.conf import settings
from django.db import transaction
from django.utils import timezone, translation
from modeltranslation.translator import translator

from cosmocritica.core.markdown import render_markdown
from cosmocritica.kb.models import KBStatus

from . import labels as L
from . import models as m
from .kb_sections import SECTIONS

DATA_DIR = Path(__file__).with_name("kb_data")
DEFAULT_STATUS = KBStatus.REVIEW
MARKDOWN_SUFFIX = "_md"
#: Child rows an entry can carry: YAML key → (model, parent field, child key field).
CHILDREN = {
    "lines": (m.GateLine, "gate", "line"),
    "options": (m.VariableOption, "variable", "key"),
}


def lang() -> str:
    return settings.MODELTRANSLATION_DEFAULT_LANGUAGE


def text_fields(model) -> tuple[str, ...]:
    """The model's translatable text fields (the ones the seed may write)."""
    return tuple(sorted(translator.get_options_for_model(model).all_fields))


def text_hash(obj, fields: Iterable[str]) -> str:
    payload = {f: getattr(obj, f"{f}_{lang()}") or "" for f in fields}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass
class ContentReport:
    updated: Counter = field(default_factory=Counter)
    unchanged: Counter = field(default_factory=Counter)
    conflicts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(sum(self.updated.values()))

    def __str__(self) -> str:
        if not self.changed and not self.conflicts and not self.errors:
            return "değişiklik yok"
        parts = [f"güncellenen {sum(self.updated.values())}", f"değişmeyen {sum(self.unchanged.values())}"]
        if self.conflicts:
            parts.append(f"editörün değiştirdiği için atlanan {len(self.conflicts)}")
        if self.errors:
            parts.append(f"hata {len(self.errors)}")
        return ", ".join(parts)


# --- loading -----------------------------------------------------------------------------


@dataclass(frozen=True)
class SectionData:
    section: str
    path: Path
    entries: dict[str, dict]


def load_data(data_dir: Path = DATA_DIR) -> list[SectionData]:
    """Every YAML file, each entry carrying the file's default status unless it sets one."""
    sections = []
    for path in sorted(data_dir.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        status = raw.get("status", DEFAULT_STATUS)
        entries = {}
        for key, values in (raw.get("entries") or {}).items():
            values = dict(values or {})
            values.setdefault("status", status)
            for child_key in CHILDREN:
                if child_key in values:
                    values[child_key] = {
                        str(k): {"status": status, **(v or {})} for k, v in values[child_key].items()
                    }
            entries[str(key)] = values
        sections.append(SectionData(str(raw.get("section", "")), path, entries))
    return sections


def generated_entries() -> dict[str, dict[str, dict]]:
    """Turkish titles for cross families and crosses (names come from labels.py)."""
    families = {
        f.key: {"title": L.cross_title(f.angle, f.source_name, None)} for f in m.CrossFamily.objects.all()
    }
    crosses = {
        c.key: {"title": L.cross_title(c.angle, c.family.source_name, c.number)}
        for c in m.IncarnationCross.objects.select_related("family")
    }
    return {"cross-family": families, "cross": crosses}


# --- validation ------------------------------------------------------------------------------


def validate_values(model, label: str, values: dict) -> list[str]:
    fields = set(text_fields(model))
    errors = [
        f"{label}: bilinmeyen alan “{name}”" for name in values if name not in fields | {"status", *CHILDREN}
    ]
    status = values.get("status")
    if status is not None and status not in KBStatus.values:
        errors.append(f"{label}: geçersiz durum “{status}”")
    for name, value in values.items():
        if name in fields and not isinstance(value, str):
            errors.append(f"{label}: “{name}” metin olmalı")
        elif name.endswith(MARKDOWN_SUFFIX) and isinstance(value, str):
            try:
                render_markdown(value)
            except Exception as exc:  # pragma: no cover - markdown-it is forgiving
                errors.append(f"{label}: “{name}” işlenemedi ({exc})")
    return errors


# --- seeding ---------------------------------------------------------------------------------


class _Writer:
    """Applies values to rows of one model and bulk-saves the changed ones."""

    def __init__(self, model, section: str, report: ContentReport, force: bool):
        self.model, self.section, self.report, self.force = model, section, report, force
        self.fields = text_fields(model)
        self.dirty: list = []

    def apply(self, obj, values: dict, label: str) -> None:
        errors = validate_values(self.model, label, values)
        if errors:
            self.report.errors.extend(errors)
            return
        current = text_hash(obj, self.fields)
        seeded = bool(obj.source_hash)
        had_text = self._has_text(obj)
        if not self.force and (current != obj.source_hash if seeded else had_text):
            self.report.conflicts.append(label)
            return
        code = lang()
        for name in self.fields:
            if name in values:
                value = values[name].strip()
                setattr(obj, name, value)
                setattr(obj, f"{name}_{code}", value)
        new = text_hash(obj, self.fields)
        # The seed gives a status once: when the row first gets text beyond its title.
        # From then on the status belongs to the editors.
        first_text = not had_text and self._has_text(obj)
        status_changed = False
        if (not seeded or first_text) and "status" in values and obj.status != values["status"]:
            obj.status, status_changed = values["status"], True
        if new == current and seeded and not status_changed:
            self.report.unchanged[self.section] += 1
            return
        obj.source_hash = new
        self.dirty.append(obj)
        self.report.updated[self.section] += 1

    def _has_text(self, obj) -> bool:
        code = lang()
        return any(getattr(obj, f"{f}_{code}") for f in self.fields if f != "title")

    def save(self) -> None:
        if not self.dirty:
            return
        code = lang()
        columns = [*self.fields, *(f"{f}_{code}" for f in self.fields), "status", "source_hash", "updated_at"]
        now = timezone.now()
        for obj in self.dirty:
            obj.updated_at = now
        self.model.objects.bulk_update(self.dirty, columns, batch_size=200)


def _seed_children(parent, child_key: str, children: dict, report: ContentReport, force: bool, label: str):
    model, parent_field, key_field = CHILDREN[child_key]
    writer = _Writer(model, f"{label.split(':')[0]}-{child_key}", report, force)
    rows = {str(getattr(o, key_field)): o for o in model.objects.filter(**{parent_field: parent})}
    for key, values in children.items():
        obj = rows.get(key)
        if obj is None:
            report.errors.append(f"{label}/{child_key}:{key}: böyle bir kayıt yok")
            continue
        writer.apply(obj, values, f"{label}/{key}")
    writer.save()


def seed_content(*, force: bool = False, data_dir: Path = DATA_DIR) -> ContentReport:
    # The plain field names write the active language's column: pin it to the default.
    with translation.override(lang()), transaction.atomic():
        return _seed(force, data_dir)


def _seed(force: bool, data_dir: Path) -> ContentReport:
    report = ContentReport()
    by_section: dict[str, dict[str, dict]] = generated_entries()
    for data in load_data(data_dir):
        if data.section not in SECTIONS:
            report.errors.append(f"{data.path.name}: bilinmeyen bölüm “{data.section}”")
            continue
        merged = by_section.setdefault(data.section, {})
        for key, values in data.entries.items():
            merged[key] = {**merged.get(key, {}), **values}

    for section, entries in by_section.items():
        model = SECTIONS[section].model
        writer = _Writer(model, section, report, force)
        rows = {o.key: o for o in model.objects.filter(key__in=list(entries))}
        children: list[tuple] = []
        for key, values in entries.items():
            obj = rows.get(key)
            label = f"{section}:{key}"
            if obj is None:
                report.errors.append(f"{label}: böyle bir kayıt yok")
                continue
            own = {k: v for k, v in values.items() if k not in CHILDREN}
            writer.apply(obj, own, label)
            children.extend((obj, k, values[k], label) for k in CHILDREN if k in values)
        writer.save()
        for parent, child_key, child_values, label in children:
            _seed_children(parent, child_key, child_values, report, force, label)
    return report


# --- coverage --------------------------------------------------------------------------------

#: What a finished entry needs, per model (beyond the title).
REQUIRED = ("keynote", "summary", "body_md")


def coverage() -> list[tuple[str, int, int, int]]:
    """``[(section, total, complete, published)]`` straight from the database."""
    rows = []
    for key, spec in SECTIONS.items():
        objs = list(spec.model.objects.all())
        complete = sum(all(getattr(o, f) for f in REQUIRED) for o in objs)
        published = sum(o.status == KBStatus.PUBLISHED for o in objs)
        rows.append((key, len(objs), complete, published))
    lines = list(m.GateLine.objects.all())
    rows.append(
        (
            "gate-lines",
            len(lines),
            sum(all(getattr(o, f) for f in REQUIRED) for o in lines),
            sum(o.status == KBStatus.PUBLISHED for o in lines),
        )
    )
    return rows

"""Original Turkish tarot texts (``kb_data/*.yaml``) → ``TarotCard`` / ``TarotText`` rows.

A card file lists cards by engine key. Each card has its own page texts and, under
``readings``, a text per topic and orientation::

    status: review            # given to each entry on its first seed (default: review)
    cards:
      major-00:
        keynote: …
        summary: …
        body: |               # the card page (Markdown) → body_md
          …
        seo_description: …
        upright_keywords: [Yeni başlangıç, Cesaret]
        reversed_keywords: [Düşüncesizlik, Erteleme]
        readings:
          general: {upright: {keynote: …, summary: …}, reversed: {…}}
          love: {…}
          career: {…}

Spread, position and pattern texts may sit in any file::

    spreads:
      three: {keynote: …, summary: …}
    positions:
      three:
        past: {keynote: …, summary: …}
    patterns:
      "suit:cups": {keynote: …, summary: …}

Ownership works as in the other knowledge bases (see ``cosmocritica.kb.seeding``): once
an editor changes a row in the admin, the seed skips it and reports a conflict unless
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
from .models import TarotCard, TarotText

DATA_DIR = Path(__file__).with_name("kb_data")
DEFAULT_STATUS = KBStatus.REVIEW
#: What a reading shows of every row.
REQUIRED = ("keynote", "summary")
#: YAML name → model field.
ALIASES = {"body": "body_md"}
#: Fields written as YAML lists, stored one item per line.
LIST_FIELDS = ("upright_keywords", "reversed_keywords")
CARD_YAML_FIELDS = ("keynote", "summary", "body", "seo_description", *LIST_FIELDS)
TEXT_YAML_FIELDS = ("keynote", "summary", "body")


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


@dataclass
class Data:
    cards: dict[str, dict] = field(default_factory=dict)
    texts: dict[str, dict] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def add(self, target: dict, key: str, values, status: str, source: str) -> None:
        if not isinstance(values, dict):
            self.errors.append(f"{source}: “{key}” bir eşleme olmalı")
            return
        if key in target:
            self.errors.append(f"{source}: “{key}” başka bir yerde de var")
        target[key] = {"status": values.get("status", status), **_joined(values)}


# --- loading -----------------------------------------------------------------------------


def _joined(values: dict) -> dict:
    """Lists of strings become one item per line; anything else is left for ``validate``."""
    out = {k: v for k, v in values.items() if k != "status"}
    for name in LIST_FIELDS:
        items = out.get(name)
        if isinstance(items, list) and all(isinstance(item, str) for item in items):
            out[name] = "\n".join(item.strip() for item in items)
    return out


def _load_file(path: Path, data: Data) -> None:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    status = raw.get("status", DEFAULT_STATUS)
    name = path.name
    for card, values in (raw.get("cards") or {}).items():
        values = dict(values or {})
        readings = values.pop("readings", None) or {}
        data.add(data.cards, str(card), values, status, name)
        if not isinstance(readings, dict):
            data.errors.append(f"{name}: “{card}” okumaları bir eşleme olmalı")
            continue
        for topic, orientations in readings.items():
            for orientation, text in (orientations or {}).items():
                data.add(data.texts, K.reading_key(str(card), topic, orientation), text, status, name)
    for spread, values in (raw.get("spreads") or {}).items():
        data.add(data.texts, K.spread_key(spread), values, status, name)
    for spread, positions in (raw.get("positions") or {}).items():
        for position, values in (positions or {}).items():
            data.add(data.texts, K.position_key(spread, position), values, status, name)
    for pattern, values in (raw.get("patterns") or {}).items():
        data.add(data.texts, K.pattern_key(str(pattern)), values, status, name)


def load_data(data_dir: Path = DATA_DIR) -> Data:
    data = Data()
    for path in sorted(data_dir.glob("*.yaml")):
        _load_file(path, data)
    return data


def validate(key: str, values: dict, known: set[str], allowed: tuple[str, ...]) -> list[str]:
    if key not in known:
        return [f"{key}: böyle bir anahtar yok"]
    errors = [f"{key}: bilinmeyen alan “{name}”" for name in values if name not in {*allowed, "status"}]
    if values.get("status") not in KBStatus.values:
        errors.append(f"{key}: geçersiz durum “{values.get('status')}”")
    for name in allowed:
        if name in values and not isinstance(values[name], str):
            kind = "metin listesi" if name in LIST_FIELDS else "metin"
            errors.append(f"{key}: “{name}” {kind} olmalı")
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
    for yaml_name, value in values.items():
        name = ALIASES.get(yaml_name, yaml_name)
        if name in fields:
            value = value.strip()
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


def _seed_model(model, entries: dict, known: set[str], allowed, force: bool, report: ContentReport) -> None:
    fields = text_fields(model)
    rows = {o.key: o for o in model.objects.filter(key__in=list(entries))}
    dirty = []
    for key, values in entries.items():
        problems = validate(key, values, known, allowed)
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
        model.objects.bulk_update(dirty, columns, batch_size=200)


def seed_content(*, force: bool = False, data_dir: Path = DATA_DIR) -> ContentReport:
    # The plain field names write the active language's column: pin it to the default.
    with translation.override(lang()), transaction.atomic():
        data = load_data(data_dir)
        report = ContentReport(errors=list(data.errors))
        _seed_model(TarotCard, data.cards, set(K.card_keys()), CARD_YAML_FIELDS, force, report)
        _seed_model(TarotText, data.texts, set(K.text_keys()), TEXT_YAML_FIELDS, force, report)
        return report


# --- coverage ----------------------------------------------------------------------------


def coverage(data_dir: Path = DATA_DIR) -> dict[str, tuple[int, int]]:
    """``{kind: (written in YAML, total keys)}``: how much of the catalogue the files cover."""
    data = load_data(data_dir)

    def written(values: dict) -> bool:
        return all(values.get(f) for f in REQUIRED)

    result = {"card": (sum(written(v) for v in data.cards.values()), len(K.card_keys()))}
    total = Counter(key.split(":")[0] for key in K.text_keys())
    done = Counter(key.split(":")[0] for key, values in data.texts.items() if written(values))
    result.update({kind: (done.get(kind, 0), n) for kind, n in total.items()})
    return result

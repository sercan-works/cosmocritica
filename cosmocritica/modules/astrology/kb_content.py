"""Original Turkish reading texts (``kb_data/*.yaml``) → ``AstroText`` rows, without overwriting editors.

``basics.yaml`` holds the signs, bodies, houses, elements and modalities; a file with
``body:`` holds that body's texts in the signs and in the houses::

    body: sun
    status: review          # given to each entry on its first seed (default: review)
    signs:
      aries: {keynote: …, summary: …}
    houses:
      1: {keynote: …, summary: …}

The North Node's texts also list what to move toward and what to loosen (the South
Node's side of the axis); a list is stored one item per line::

    signs:
      taurus:
        keynote: …
        summary: …
        toward: [Kendi emeğinizle güvence kurmak, …]
        release: [Hayatı sürekli kriz içinde yaşamak, …]

Aspect texts may sit in any file without ``body:``: ``aspects`` (by type) and
``pairs`` (two points, then the tone)::

    aspects:
      trine: {keynote: …, summary: …}
    pairs:
      sun-moon:
        blend: {keynote: …, summary: …}
        soft: {…}
        hard: {…}

Money texts sit under ``money`` in a file without ``body:``; the 2nd house signs also
carry ``toward`` and ``release`` lists::

    money:
      signs: {taurus: {keynote: …, summary: …, toward: […], release: […]}}
      rulers: {10: {…}}      # where the 2nd house's ruler sits
      jupiter: {5: {…}}      # Jupiter's house
      planets: {saturn: {…}} # a planet in the 2nd house

Synastry texts sit under ``synastry`` in a file without ``body:``. Pair texts name the
two people (``{a}`` owns the pair's first point, ``{b}`` the second; see ``named``)::

    synastry:
      pairs:
        moon-venus:
          soft: {keynote: "{b}, {a:nin} duygularına şefkatle karşılık verir", summary: …}
      houses:                 # {a} owns the planet, {b} the house
        venus:
          7: {keynote: "{a}, {b:nin} ilişki alanına sevgi getirir", summary: …}
      areas:
        moods: {high: {…}, mid: {…}, low: {…}, quiet: {…}}
      overall: {high: {…}, mid: {…}, low: {…}}

Daily-transit texts sit under ``transits`` in a file without ``body:``::

    transits:
      pairs:                  # a transiting planet → one of your natal points, by tone
        venus-sun: {blend: {…}, soft: {…}, hard: {…}}
        moon-sun: {blend: {…}, hard: {…}}   # the Moon: conjunction and opposition only
      moon_signs: {leo: {…}}  # the Moon's sign that day
      houses:                 # the Moon or the Sun passing one of your houses
        moon: {5: {…}}
      phases: {new_moon: {…}, first_quarter: {…}, full_moon: {…}, last_quarter: {…}}
      stations: {mercury: {retro: {…}, direct: {…}}}
      days: {flow: {…}, mixed: {…}, tense: {…}, quiet: {…}}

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
from . import named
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
    "aspects": K.aspect_key,
}
#: Group name under ``money:`` → key builder.
MONEY_GROUPS = {
    "signs": K.money_sign_key,
    "rulers": K.money_ruler_key,
    "jupiter": K.money_jupiter_key,
    "planets": K.money_planet_key,
}
#: What the reading shows of every row.
REQUIRED = ("keynote", "summary")
#: Fields written as YAML lists, stored one item per line.
LIST_FIELDS = ("toward", "release")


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


def _joined(values: dict) -> dict:
    """Lists of strings become one item per line; anything else is left for ``validate``."""
    out = dict(values)
    for name in LIST_FIELDS:
        items = out.get(name)
        if isinstance(items, list) and all(isinstance(item, str) for item in items):
            out[name] = "\n".join(item.strip() for item in items)
    return out


def _entries(raw: dict, group: str, build, status: str) -> dict[str, dict]:
    return {build(k): {"status": status, **_joined(v or {})} for k, v in (raw.get(group) or {}).items()}


def _pair_entries(raw: dict, status: str) -> dict[str, dict]:
    entries = {}
    for pair, tones in (raw.get("pairs") or {}).items():
        a, _sep, b = str(pair).partition("-")
        for tone, values in (tones or {}).items():
            entries[K.pair_key(a, b, tone)] = {"status": status, **_joined(values or {})}
    return entries


def _money_entries(raw: dict, status: str) -> dict[str, dict]:
    money = raw.get("money") or {}
    return {
        key: v for g, build in MONEY_GROUPS.items() for key, v in _entries(money, g, build, status).items()
    }


def _synastry_entries(raw: dict, status: str) -> dict[str, dict]:
    synastry = raw.get("synastry") or {}
    entries = {}
    for pair, tones in (synastry.get("pairs") or {}).items():
        a, _sep, b = str(pair).partition("-")
        for tone, values in (tones or {}).items():
            entries[K.syn_pair_key(a, b, tone)] = {"status": status, **_joined(values or {})}
    for body, houses in (synastry.get("houses") or {}).items():
        for house, values in (houses or {}).items():
            entries[K.syn_house_key(body, house)] = {"status": status, **_joined(values or {})}
    for area, bands in (synastry.get("areas") or {}).items():
        for band, values in (bands or {}).items():
            entries[K.syn_area_key(area, band)] = {"status": status, **_joined(values or {})}
    for band, values in (synastry.get("overall") or {}).items():
        entries[K.syn_all_key(band)] = {"status": status, **_joined(values or {})}
    return entries


def _transit_entries(raw: dict, status: str) -> dict[str, dict]:
    transits = raw.get("transits") or {}
    found: list[tuple[str, dict]] = []
    for pair, tones in (transits.get("pairs") or {}).items():
        body, _sep, target = str(pair).partition("-")
        found += [(K.tr_pair_key(body, target, tone), v) for tone, v in (tones or {}).items()]
    found += [(K.tr_sign_key("moon", sign), v) for sign, v in (transits.get("moon_signs") or {}).items()]
    for body, houses in (transits.get("houses") or {}).items():
        found += [(K.tr_house_key(body, house), v) for house, v in (houses or {}).items()]
    found += [(K.phase_key(phase), v) for phase, v in (transits.get("phases") or {}).items()]
    for body, directions in (transits.get("stations") or {}).items():
        found += [(K.station_key(d, body), v) for d, v in (directions or {}).items()]
    found += [(K.day_key(band), v) for band, v in (transits.get("days") or {}).items()]
    return {key: {"status": status, **_joined(values or {})} for key, values in found}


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
            groups["pairs"] = _pair_entries(raw, status)
            groups["money"] = _money_entries(raw, status)
            groups["synastry"] = _synastry_entries(raw, status)
            groups["transits"] = _transit_entries(raw, status)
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
        f"{key}: “{name}” metin listesi olmalı" if name in LIST_FIELDS else f"{key}: “{name}” metin olmalı"
        for name in fields
        if name in values and not isinstance(values[name], str)
    ]
    for name in fields:
        if isinstance(values.get(name), str):
            bad = named.problems(values[name], named=K.has_names(key))
            errors += [f"{key}: “{name}” içinde geçersiz yer tutucu {token}" for token in bad]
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

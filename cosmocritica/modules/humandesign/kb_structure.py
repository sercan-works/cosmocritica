"""Keep the knowledge base's *structure* in step with the engine's data tables.

Runs after every ``migrate`` (and from ``seed_hd_kb``). Creates missing rows with
placeholder titles and updates structural fields (which centre a gate sits in,
a channel's gates and circuit…). It never touches texts: titles and bodies
written in the admin or seeded from YAML are left alone.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from django.conf import settings
from django.db import transaction
from modeltranslation.utils import build_localized_fieldname

from cosmocritica.astro.bodies import HD_BODIES

from . import labels as L
from . import models as m
from .engine.analysis import cross_family
from .engine.data.centers import CENTER_GROUPS, CENTERS
from .engine.data.channels import CHANNELS
from .engine.data.crosses import CROSSES
from .engine.data.fixing import FIXING
from .engine.data.gates import GATES
from .engine.data.types import AUTHORITIES, DEFINITIONS, PROFILES, TYPES
from .engine.data.variables import (
    COGNITION,
    DETERMINATION,
    ENVIRONMENT,
    MOTIVATION,
    PERSPECTIVE,
    SENSE,
    VARIABLE_SOURCES,
)
from .engine.data.wheel import QUARTERS

AUTHORITY_CENTERS = {
    "emotional": "solar_plexus",
    "sacral": "sacral",
    "splenic": "spleen",
    "ego_manifested": "heart",
    "ego_projected": "heart",
    "self_projected": "g",
}
VARIABLE_VALUES: dict[str, dict[int, str]] = {
    "determination": {c: row[0] for c, row in DETERMINATION.items()},
    "environment": {c: row[0] for c, row in ENVIRONMENT.items()},
    "motivation": MOTIVATION,
    "perspective": PERSPECTIVE,
    "cognition": COGNITION,
    "sense": SENSE,
}

logger = logging.getLogger(__name__)


@dataclass
class SyncReport:
    created: dict[str, int] = field(default_factory=dict)
    updated: dict[str, int] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        return any(self.created.values()) or any(self.updated.values())

    def __str__(self) -> str:
        parts = [
            f"{name}: +{self.created.get(name, 0)} ~{self.updated.get(name, 0)}"
            for name in sorted(set(self.created) | set(self.updated))
            if self.created.get(name) or self.updated.get(name)
        ]
        return ", ".join(parts) or "değişiklik yok"


@dataclass(frozen=True)
class Row:
    key: object
    fields: dict  # structural, kept in sync
    title: str  # placeholder, set on creation only


def _title_field() -> str:
    return build_localized_fieldname("title", settings.MODELTRANSLATION_DEFAULT_LANGUAGE)


def _sync(model, rows: Iterable[Row], report: SyncReport, *, key_of: Callable = lambda obj: obj.key) -> dict:
    """Create/update ``model`` rows; returns ``{key: instance}`` for every row."""
    existing = {key_of(obj): obj for obj in model.objects.all()}
    create, update, changed_fields = [], [], set()
    title_field = _title_field()
    for row in rows:
        obj = existing.get(row.key)
        if obj is None:
            obj = model(**row.fields, **{"title": row.title, title_field: row.title})
            create.append(obj)
            existing[row.key] = obj
            continue
        dirty = [name for name, value in row.fields.items() if getattr(obj, name) != value]
        for name in dirty:
            setattr(obj, name, row.fields[name])
        if dirty:
            update.append(obj)
            changed_fields.update(dirty)
    if create:
        model.objects.bulk_create(create)
    if update:
        model.objects.bulk_update(update, sorted(changed_fields))
    name = model._meta.model_name
    report.created[name] = report.created.get(name, 0) + len(create)
    report.updated[name] = report.updated.get(name, 0) + len(update)
    return existing


def _entry(key: str, slug: str, order: int, **fields) -> dict:
    return {"key": key, "slug": slug, "order": order, **fields}


@transaction.atomic
def sync_structure() -> SyncReport:
    report = SyncReport()

    centers = _sync(
        m.Center,
        (
            Row(k, _entry(k, L.CENTERS[k].slug, i, groups=list(CENTER_GROUPS[k])), str(L.CENTERS[k]))
            for i, k in enumerate(CENTERS)
        ),
        report,
    )
    quarters = _sync(
        m.Quarter,
        (Row(k, _entry(k, L.QUARTERS[k].slug, i), str(L.QUARTERS[k])) for i, k in enumerate(QUARTERS)),
        report,
    )
    groups = _sync(
        m.Circuit,
        (
            Row(k, _entry(k, L.CIRCUITS[k].slug, i, is_group=True, parent_id=None), str(L.CIRCUITS[k]))
            for i, k in enumerate(L.CIRCUIT_GROUP_KEYS)
        ),
        report,
    )
    circuits = _sync(
        m.Circuit,
        (
            Row(
                k,
                _entry(k, L.CIRCUITS[k].slug, 10 + i, is_group=False, parent_id=groups[parent].pk),
                str(L.CIRCUITS[k]),
            )
            for i, (k, parent) in enumerate(L.CIRCUIT_PARENTS.items())
        ),
        report,
    )
    planets = _sync(
        m.Planet,
        (
            Row(str(b), _entry(str(b), L.PLANETS[b].slug, i, symbol=L.PLANETS[b].symbol), str(L.PLANETS[b]))
            for i, b in enumerate(HD_BODIES)
        ),
        report,
    )
    gates = _sync(
        m.Gate,
        (
            Row(
                str(n),
                _entry(
                    str(n),
                    str(n),
                    n,
                    number=n,
                    center_id=centers[row.center].pk,
                    quarter_id=quarters[row.quarter].pk,
                    wheel_index=row.wheel_index,
                ),
                f"{n}. Kapı",
            )
            for n, row in GATES.items()
        ),
        report,
    )

    def line_fields(gate: int, line: int) -> dict:
        exalted, detriment = FIXING.get((gate, line), (None, None))
        return {
            "gate_id": gates[str(gate)].pk,
            "line": line,
            "exalted_id": planets[exalted].pk if exalted else None,
            "detriment_id": planets[detriment].pk if detriment else None,
        }

    gate_numbers = {obj.pk: number for number, obj in ((int(k), v) for k, v in gates.items())}
    _sync(
        m.GateLine,
        (Row((n, line), line_fields(n, line), f"{n}.{line}") for n in GATES for line in range(1, 7)),
        report,
        key_of=lambda obj: (gate_numbers[obj.gate_id], obj.line),
    )
    all_circuits = {**groups, **circuits}
    _sync(
        m.Channel,
        (
            Row(
                f"{a}-{b}",
                _entry(
                    f"{a}-{b}",
                    f"{a}-{b}",
                    i,
                    gate_a_id=gates[str(a)].pk,
                    gate_b_id=gates[str(b)].pk,
                    channel_type=row.channel_type,
                    circuit_id=all_circuits[row.circuit].pk,
                ),
                f"{a}-{b} Kanalı",
            )
            for i, row in enumerate(CHANNELS)
            for a, b in [row.gates]
        ),
        report,
    )
    _sync(
        m.HDType,
        (Row(k, _entry(k, L.TYPES[k].slug, i), str(L.TYPES[k])) for i, k in enumerate(TYPES)),
        report,
    )
    _sync(
        m.Authority,
        (
            Row(
                k,
                _entry(
                    k,
                    L.AUTHORITIES[k].slug,
                    i,
                    center_id=centers[AUTHORITY_CENTERS[k]].pk if k in AUTHORITY_CENTERS else None,
                ),
                str(L.AUTHORITIES[k]),
            )
            for i, k in enumerate(AUTHORITIES)
        ),
        report,
    )
    _sync(
        m.LineArchetype,
        (
            Row(str(n), _entry(str(n), term.slug, n, line=n), f"{n}. çizgi: {term}")
            for n, term in L.LINES.items()
        ),
        report,
    )
    _sync(
        m.Profile,
        (
            Row(
                f"{p}/{d}",
                _entry(
                    f"{p}/{d}",
                    f"{p}-{d}",
                    i,
                    personality_line=p,
                    design_line=d,
                    angle=angle,
                    group=group,
                ),
                str(L.profile_term(f"{p}/{d}")),
            )
            for i, ((p, d), (angle, group)) in enumerate(PROFILES.items())
        ),
        report,
    )
    _sync(
        m.DefinitionType,
        (
            Row(k, _entry(k, L.DEFINITIONS[k].slug, i), str(L.DEFINITIONS[k]))
            for i, k in enumerate(DEFINITIONS)
        ),
        report,
    )
    variable_keys = (*VARIABLE_SOURCES, "cognition", "sense")
    variables = _sync(
        m.Variable,
        (Row(k, _entry(k, L.VARIABLES[k].slug, i), str(L.VARIABLES[k])) for i, k in enumerate(variable_keys)),
        report,
    )
    variable_keys_by_pk = {v.pk: k for k, v in variables.items()}
    _sync(
        m.VariableOption,
        (
            Row(
                (var, key),
                {"variable_id": variables[var].pk, "key": key, "number": number},
                str(L.VARIABLE_KINDS[var][key]),
            )
            for var in variable_keys
            for number, key in VARIABLE_VALUES[var].items()
        ),
        report,
        key_of=lambda obj: (variable_keys_by_pk[obj.variable_id], obj.key),
    )

    family_rows: dict[str, Row] = {}
    for row in CROSSES:
        family_en, _number = cross_family(row.title_en)
        key = L.cross_family_key(row.angle, family_en)
        family_rows.setdefault(
            key,
            Row(
                key,
                _entry(key, key, len(family_rows), angle=row.angle, source_name=family_en),
                L.cross_title(row.angle, family_en, None),
            ),
        )
    families = _sync(m.CrossFamily, family_rows.values(), report)

    def cross_row(i: int, row) -> Row:
        family_en, number = cross_family(row.title_en)
        key = f"{row.angle}-{row.p_sun}"
        fields = _entry(
            key,
            L.cross_slug(key),
            i,
            family_id=families[L.cross_family_key(row.angle, family_en)].pk,
            angle=row.angle,
            number=number,
            p_sun=row.p_sun,
            p_earth=row.p_earth,
            d_sun=row.d_sun,
            d_earth=row.d_earth,
            source_name=row.title_en,
        )
        return Row(key, fields, L.cross_title(row.angle, family_en, number))

    _sync(m.IncarnationCross, (cross_row(i, row) for i, row in enumerate(CROSSES)), report)
    _sync(
        m.GlossaryTerm,
        (Row(k, _entry(k, t.slug, i), str(t)) for i, (k, t) in enumerate(L.GLOSSARY.items())),
        report,
    )
    return report


def on_post_migrate(sender, app_config=None, using="default", **kwargs) -> None:
    if app_config is None or app_config.label != "humandesign":
        return
    from django.utils import translation

    from .kb_content import seed_content

    with translation.override(settings.LANGUAGE_CODE):
        sync_structure()
    report = seed_content()
    for problem in report.errors + [f"atlandı (editör değiştirmiş): {c}" for c in report.conflicts]:
        logger.warning("KB metni: %s", problem)

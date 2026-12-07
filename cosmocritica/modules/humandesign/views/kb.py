"""Knowledge-base pages: index, one list per section, one page per entry.

Entries without published text still answer 200 (chart pages link to every
attribute) but carry a "being written" note and ``noindex``.
"""

from __future__ import annotations

from collections import defaultdict

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.core.policy import PolicyDenied, denied_response, enforce
from cosmocritica.kb.models import KBStatus

from .. import labels as L
from .. import models as m
from ..engine.data.types import ALLOWED_AUTHORITIES, PROFILES
from ..engine.data.wheel import WHEEL, WHEEL_INDEX
from ..kb_search import MAX_QUERY, jump_url, search
from ..kb_sections import SECTIONS, kb_url
from ..presenters import Attr

VARIABLE_POSITIONS = {
    "determination": gettext_lazy("sol üst ok · Tasarım Güneşi"),
    "environment": gettext_lazy("sol alt ok · Tasarım Kuzey Düğümü"),
    "motivation": gettext_lazy("sağ üst ok · Kişilik Güneşi"),
    "perspective": gettext_lazy("sağ alt ok · Kişilik Kuzey Düğümü"),
    "cognition": gettext_lazy("Tasarım Güneşi'nin tonu"),
    "sense": gettext_lazy("Kişilik Güneşi'nin tonu"),
}


def _link(obj, label: str | None = None, note: str = "") -> dict:
    return {"label": label or obj.title, "url": obj.get_absolute_url(), "note": note}


def _block(anchor: str, title: str, md: str = "", **extra) -> dict:
    return {"id": anchor, "title": title, "md": md, **extra}


# --- per-section page builders: (obj) → {"facts": [...], "blocks": [...], "related": [...]} ----------


def _center(obj: m.Center) -> dict:
    gates = list(obj.gates.order_by("number"))
    channels = m.Channel.objects.filter(gate_a__center=obj) | m.Channel.objects.filter(gate_b__center=obj)
    return {
        "facts": [Attr(_("Grup"), ", ".join(L.label(L.CENTER_GROUPS, g) for g in obj.groups))]
        + ([Attr(_("Biyolojik karşılık"), obj.biology)] if obj.biology else []),
        "blocks": [
            _block("tanimli", _("Tanımlı olduğunda"), obj.defined_md),
            _block("tanimsiz", _("Tanımsız olduğunda"), obj.undefined_md),
            _block("acik", _("Tamamen açık olduğunda"), obj.open_md),
        ]
        + (
            [_block("benlik-disi", _("Benlik-dışı sorusu"), obj.not_self_question)]
            if obj.not_self_question
            else []
        ),
        "related": [
            {"title": _("Kapılar"), "items": [_link(g) for g in gates]},
            {"title": _("Kanallar"), "items": [_link(c) for c in channels.distinct().order_by("order")]},
        ],
    }


def _line_heading(gate: int, line: m.GateLine) -> str:
    key = f"{gate}.{line.line}"
    return key if line.title in ("", key) else f"{key} · {line.title}"


def _gate(obj: m.Gate) -> dict:
    opposite = WHEEL[(WHEEL_INDEX[obj.number] + 32) % 64]
    channels = (m.Channel.objects.filter(gate_a=obj) | m.Channel.objects.filter(gate_b=obj)).order_by("order")
    lines = obj.lines.select_related("exalted", "detriment").order_by("line")
    facts = [
        Attr(_("Merkez"), obj.center.title, obj.center.get_absolute_url()),
        Attr(_("Çeyrek"), obj.quarter.title, obj.quarter.get_absolute_url()),
        Attr(
            _("Karşıt kapı"),
            m.Gate.objects.filter(number=opposite).values_list("title", flat=True).first() or str(opposite),
            kb_url("gate", opposite),
        ),
    ]
    if obj.iching_name:
        facts.append(Attr(_("I Ching"), obj.iching_name))
    if obj.penta_family_keynote:
        facts.append(
            Attr(_("Aile pentasındaki rolü"), obj.penta_family_keynote, kb_url("glossary", "composite"))
        )
    blocks = []
    for line in lines:
        marks = []
        if line.exalted:
            marks.append(f"▲ {line.exalted.title}")
        if line.detriment:
            marks.append(f"▼ {line.detriment.title}")
        blocks.append(
            _block(line.anchor, _line_heading(obj.number, line), line.body_md, keynote=line.keynote,
                   note=" ".join(marks))
        )  # fmt: skip
    return {
        "facts": facts,
        "blocks": blocks,
        "related": [{"title": _("Kanallar"), "items": [_link(c) for c in channels]}],
    }


def _channel(obj: m.Channel) -> dict:
    a, b = obj.gate_a, obj.gate_b
    return {
        "facts": [
            Attr(_("Kapılar"), f"{a.number} · {b.number}"),
            Attr(_("Merkezler"), f"{a.center.title} – {b.center.title}"),
            Attr(_("Kanal türü"), L.label(L.CHANNEL_TYPES, obj.channel_type)),
            Attr(_("Devre"), obj.circuit.title, obj.circuit.get_absolute_url()),
        ],
        "related": [
            {"title": _("Kapılar"), "items": [_link(a), _link(b)]},
            {"title": _("Merkezler"), "items": [_link(a.center), _link(b.center)]},
        ],
    }  # fmt: skip


def _type(obj: m.HDType) -> dict:
    from ..engine.data.types import TYPE_TRAITS

    strategy, signature, not_self = TYPE_TRAITS[obj.key]
    authorities = m.Authority.objects.filter(key__in=ALLOWED_AUTHORITIES[obj.key]).order_by("order")
    facts = []
    if obj.population_pct is not None:
        facts.append(Attr(_("Nüfustaki oranı"), f"%{obj.population_pct}"))
    if obj.aura:
        facts.append(Attr(_("Aura"), obj.aura))
    return {
        "facts": facts,
        "blocks": [
            _block("strateji", _("Strateji: %(s)s") % {"s": L.label(L.STRATEGIES, strategy)}, obj.strategy_md),
            _block("imza", _("İmza: %(s)s") % {"s": L.label(L.SIGNATURES, signature)}, obj.signature_md),
            _block("benlik-disi", _("Benlik-dışı tema: %(s)s") % {"s": L.label(L.NOT_SELF, not_self)}, obj.not_self_md),
        ],
        "related": [{"title": _("Bu tipte görülebilen otoriteler"), "items": [_link(a) for a in authorities]}],
    }  # fmt: skip


def _authority(obj: m.Authority) -> dict:
    types = [t for t, allowed in ALLOWED_AUTHORITIES.items() if obj.key in allowed]
    return {
        "facts": [Attr(_("Merkez"), obj.center.title, obj.center.get_absolute_url())] if obj.center else [],
        "related": [
            {"title": _("Bu otoriteye sahip olabilen tipler"),
             "items": [_link(t) for t in m.HDType.objects.filter(key__in=types).order_by("order")]}
        ],
    }  # fmt: skip


def _profile(obj: m.Profile) -> dict:
    lines = {line.line: line for line in m.LineArchetype.objects.all()}
    p, d = lines[obj.personality_line], lines[obj.design_line]
    return {
        "facts": [
            Attr(_("Kişilik çizgisi"), p.title, p.get_absolute_url()),
            Attr(_("Tasarım çizgisi"), d.title, d.get_absolute_url()),
            Attr(_("Açı"), L.label(L.ANGLES, obj.angle)),
            Attr(_("Kader grubu"), L.label(L.PROFILE_GROUPS, obj.group)),
        ]
    }


def _line(obj: m.LineArchetype) -> dict:
    keys = [f"{p}/{d}" for p, d in PROFILES if obj.line in (p, d)]
    profiles = m.Profile.objects.filter(key__in=keys).order_by("order")
    return {"related": [{"title": _("Bu çizgiyi içeren profiller"), "items": [_link(p) for p in profiles]}]}


def _variable(obj: m.Variable) -> dict:
    return {
        "facts": [Attr(_("Nereden okunur"), str(VARIABLE_POSITIONS.get(obj.key, "")))],
        "blocks": [
            _block(o.anchor, f"{o.number} · {o.title}", o.body_md, keynote=o.keynote)
            for o in obj.options.order_by("number")
        ],
        "related": [{"title": _("Diğer değişkenler"), "items": [_link(v) for v in m.Variable.objects.exclude(pk=obj.pk)]}],
    }  # fmt: skip


def _planet(obj: m.Planet) -> dict:
    return {"facts": [Attr(_("Sembol"), obj.symbol)] if obj.symbol else []}


def _circuit(obj: m.Circuit) -> dict:
    facts = []
    if obj.parent_id:
        facts.append(Attr(_("Devre grubu"), obj.parent.title, obj.parent.get_absolute_url()))
    related = []
    children = list(obj.children.order_by("order"))
    if children:
        related.append({"title": _("Devreler"), "items": [_link(c) for c in children]})
    circuits = [obj, *children]
    channels = m.Channel.objects.filter(circuit__in=circuits).order_by("order")
    related.append({"title": _("Kanallar"), "items": [_link(c) for c in channels]})
    return {"facts": facts, "related": related}


def _quarter(obj: m.Quarter) -> dict:
    gates = obj.gates.order_by("wheel_index")
    return {"related": [{"title": _("Kapılar (çark sırasıyla)"), "items": [_link(g) for g in gates]}]}  # fmt: skip


def _cross(obj: m.IncarnationCross) -> dict:
    roles = (_("Kişilik Güneşi"), _("Kişilik Dünyası"), _("Tasarım Güneşi"), _("Tasarım Dünyası"))
    gates = {g.number: g for g in m.Gate.objects.filter(number__in=obj.gates)}
    return {
        "facts": [
            Attr(_("Açı"), L.label(L.ANGLES, obj.angle)),
            Attr(_("Aile"), obj.family.title, obj.family.get_absolute_url()),
            Attr(_("Kaynaktaki adı"), obj.source_name),
        ],
        "related": [
            {"title": _("Kapılar"),
             "items": [_link(gates[n], f"{role}: {gates[n].title}") for role, n in zip(roles, obj.gates, strict=True)]}
        ],
    }  # fmt: skip


def _cross_family(obj: m.CrossFamily) -> dict:
    crosses = obj.crosses.order_by("number", "order")
    return {
        "facts": [Attr(_("Açı"), L.label(L.ANGLES, obj.angle)), Attr(_("Kaynaktaki adı"), obj.source_name)],
        "related": [{"title": _("Bu ailedeki haçlar"), "items": [_link(c) for c in crosses]}],
    }


BUILDERS = {
    "center": _center,
    "gate": _gate,
    "channel": _channel,
    "type": _type,
    "authority": _authority,
    "profile": _profile,
    "line": _line,
    "variable": _variable,
    "planet": _planet,
    "circuit": _circuit,
    "quarter": _quarter,
    "cross": _cross,
    "cross-family": _cross_family,
}

# --- lists -------------------------------------------------------------------------


def _groups(section: str, entries: list) -> list[dict]:
    """Group long lists (gates by centre, channels by circuit, crosses by angle)."""
    if section == "gate":
        by_center: dict = defaultdict(list)
        for gate in entries:
            by_center[gate.center].append(gate)
        return [
            {"title": c.title, "url": c.get_absolute_url(), "items": items} for c, items in by_center.items()
        ]
    if section == "cross":
        by_angle: dict = defaultdict(list)
        for cross in entries:
            by_angle[cross.angle].append(cross)
        return [
            {"title": L.label(L.CROSS_ANGLES, a), "items": by_angle[a]}
            for a in ("R", "J", "L")
            if by_angle[a]
        ]
    if section == "channel":
        by_circuit: dict = defaultdict(list)
        for ch in entries:
            by_circuit[ch.circuit].append(ch)
        return [
            {"title": c.title, "url": c.get_absolute_url(), "items": items} for c, items in by_circuit.items()
        ]
    return [{"title": "", "items": entries}]


LIST_RELATED = {
    "gate": ("center", "quarter"),
    "channel": ("circuit", "gate_a", "gate_b"),
    "cross": ("family",),
    "circuit": ("parent",),
}


def kb_index(request):
    sections = [
        {"spec": spec, "count": spec.model.objects.count(), "url": reverse(f"humandesign:kb-{key}-list")}
        for key, spec in SECTIONS.items()
    ]
    return render(request, "humandesign/kb/index.html", {"sections": sections})


def kb_list(request, section: str):
    spec = SECTIONS.get(section)
    if spec is None:
        raise Http404
    qs = spec.model.objects.all()
    if related := LIST_RELATED.get(section):
        qs = qs.select_related(*related)
    if section == "gate":
        qs = qs.order_by("center__order", "number")
    elif section == "channel":
        qs = qs.order_by("circuit__order", "order")
    entries = list(qs)
    return render(
        request,
        "humandesign/kb/list.html",
        {
            "spec": spec,
            "section": section,
            "groups": _groups(section, entries),
            "count": len(entries),
            "sections": [(k, v, reverse(f"humandesign:kb-{k}-list")) for k, v in SECTIONS.items()],
        },
    )


def kb_entry(request, section: str, slug: str):
    spec = SECTIONS.get(section)
    if spec is None:
        raise Http404
    obj = get_object_or_404(spec.model, slug=slug)
    page = {"facts": [], "blocks": [], "related": [], **BUILDERS.get(section, lambda o: {})(obj)}
    log_event(
        request,
        EventType.KB_VIEWED,
        object_type=f"humandesign.{section}",
        object_key=obj.key,
        meaningful=False,
    )
    request.activity_logged = True
    response = render(
        request,
        "humandesign/kb/entry.html",
        {
            "spec": spec,
            "section": section,
            "entry": obj,
            "page": page,
            "is_draft": obj.status != KBStatus.PUBLISHED,
            "in_review": obj.status == KBStatus.REVIEW,
            "list_url": reverse(f"humandesign:kb-{section}-list"),
        },
    )
    if obj.status != KBStatus.PUBLISHED:
        response["X-Robots-Tag"] = "noindex"
    return response


def kb_search(request):
    """``?q=``: numbers jump to their entry, words search every section's texts."""
    q = " ".join(request.GET.get("q", "").split())[:MAX_QUERY]
    if not q:
        return render(request, "humandesign/kb/search.html", {"q": "", "hits": [], "searched": False})
    try:
        enforce(request, "kb.search")
    except PolicyDenied as denied:
        return denied_response(request, denied.decision)
    url = jump_url(q)
    hits = [] if url else search(q)
    log_event(
        request,
        EventType.KB_SEARCH,
        object_type="humandesign.kb",
        metadata={"q": q, "results": 1 if url else len(hits), "jump": bool(url)},
        meaningful=False,
    )
    request.activity_logged = True
    if url:
        return redirect(url)
    response = render(request, "humandesign/kb/search.html", {"q": q, "hits": hits, "searched": True})
    response["X-Robots-Tag"] = "noindex"
    return response

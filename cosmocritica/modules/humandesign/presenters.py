"""Engine output → what chart templates show: Turkish labels and a KB link for every attribute."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from django.utils.translation import gettext as _

from cosmocritica.astro.bodies import HD_BODIES
from cosmocritica.charts.forms import format_offset
from cosmocritica.charts.models import Chart, ChartMember, LocalTimeStatus, TimeAccuracy

from . import labels as L
from .bodygraph.state import state_from_topology
from .engine.data.centers import CENTERS
from .engine.data.channels import CHANNELS
from .engine.data.penta import CHANNELS as PENTA_CHANNELS
from .engine.graph import channels_by_key
from .kb_sections import gate_line_url, kb_url, variable_option_url
from .models import PersonDesign

CHANNEL_ROWS = {f"{a}-{b}": row for row in CHANNELS for a, b in [row.gates]}


@dataclass
class Attr:
    """One labelled attribute: ``label: value`` where value links to the KB."""

    label: str
    value: str
    url: str = ""
    note: str = ""
    key: str = ""


@dataclass
class Uncertain:
    label: str
    options: list[dict] = field(default_factory=list)  # [{value, url, share_pct}]


def _pct(share: float) -> int:
    return round(share * 100)


def type_label(analysis: dict) -> str:
    label = L.label(L.TYPES, analysis["type"])
    kind = analysis.get("projector_kind")
    return f"{label} ({L.label(L.PROJECTOR_KINDS, kind)})" if kind else label


def cross_label(cross: dict) -> str:
    gates = cross["gates"]
    return f"{L.cross_title(cross['angle'], cross['family_en'], cross['number'])} ({gates[0]}/{gates[1]} | {gates[2]}/{gates[3]})"


def headline(analysis: dict) -> list[Attr]:
    """The attributes the hero summary and the chart page lead with."""
    hd_type = analysis["type"]
    definition = L.label(L.DEFINITIONS, analysis["definition"])
    if analysis.get("split_kind"):
        definition = f"{definition} ({L.label(L.SPLIT_KINDS, analysis['split_kind'])})"
    return [
        Attr(_("Tip"), type_label(analysis), kb_url("type", hd_type), key="type"),
        Attr(_("Strateji"), L.label(L.STRATEGIES, analysis["strategy"]), kb_url("type", hd_type, "strateji"), key="strategy"),
        Attr(_("Otorite"), L.label(L.AUTHORITIES, analysis["authority"]), kb_url("authority", analysis["authority"]), key="authority"),
        Attr(_("Profil"), str(L.profile_term(analysis["profile"])), kb_url("profile", analysis["profile"]), key="profile"),
        Attr(_("Tanım"), definition, kb_url("definition", analysis["definition"]), key="definition"),
        Attr(_("Enkarnasyon haçı"), cross_label(analysis["cross"]), kb_url("cross", analysis["cross"]["key"]), key="cross"),
        Attr(_("İmza"), L.label(L.SIGNATURES, analysis["signature"]), kb_url("type", hd_type, "imza"), key="signature"),
        Attr(_("Benlik-dışı tema"), L.label(L.NOT_SELF, analysis["not_self"]), kb_url("type", hd_type, "benlik-disi"), key="not_self"),
    ]  # fmt: skip


def variables_rows(variables: dict) -> list[Attr]:
    rows = []
    for key in ("determination", "environment", "motivation", "perspective"):
        v = variables[key]
        kind = L.label(L.VARIABLE_KINDS[key], v["kind"])
        if v.get("variant"):
            kind = f"{kind} — {L.label(L.VARIANTS, v['variant'])}"
        note = _("%(side)s ok · %(orientation)s · renk %(color)s, ton %(tone)s") % {
            "side": L.label(L.ORIENTATIONS, v["orientation"]).capitalize(),
            "orientation": L.label(L.ORIENTATIONS, v["orientation_name"]),
            "color": v["color"],
            "tone": v["tone"],
        }
        rows.append(Attr(str(L.VARIABLES[key]), kind, variable_option_url(key, v["kind"]), note, key))
    for key in ("cognition", "sense"):
        rows.append(
            Attr(
                str(L.VARIABLES[key]),
                L.label(L.VARIABLE_KINDS[key], variables[key]),
                variable_option_url(key, variables[key]),
                key=key,
            )
        )
    return rows


def activation_cell(act: dict) -> dict:
    fixing = L.FIXING.get(act.get("fixing") or "")
    return {
        "gate": act["gate"],
        "line": act["line"],
        "gate_line": f"{act['gate']}.{act['line']}",
        "url": gate_line_url(act["gate"], act["line"]),
        "detail": f"{act['color']}·{act['tone']}·{act['base']}",
        "fixing": fixing.symbol if fixing else "",
        "fixing_label": str(fixing) if fixing else "",
    }


def activation_rows(activations: dict) -> list[dict]:
    rows = []
    for body in HD_BODIES:
        term = L.PLANETS[str(body)]
        rows.append(
            {
                "body": str(body),
                "label": str(term),
                "symbol": term.symbol,
                "url": kb_url("planet", str(body)),
                "personality": activation_cell(activations["personality"][str(body)]),
                "design": activation_cell(activations["design"][str(body)]),
            }
        )
    return rows


def center_rows(states: dict) -> list[dict]:
    return [
        {
            "key": c,
            "label": str(L.CENTERS[c]),
            "state": states.get(c, "open"),
            "state_label": L.label(L.CENTER_STATES, states.get(c, "open")),
            "url": kb_url("center", c),
        }
        for c in CENTERS
    ]


def channel_rows(channels: Sequence[dict], extra: dict | None = None) -> list[dict]:
    rows = []
    for ch in channels:
        key = ch["key"] if "key" in ch else ch["channel"]
        info = channels_by_key()[key]
        rows.append(
            {
                "key": key,
                "url": kb_url("channel", key),
                "gates": [{"number": g, "url": kb_url("gate", g)} for g in info.gates],
                "centers": [{"label": str(L.CENTERS[c]), "url": kb_url("center", c)} for c in info.centers],
                "type": L.label(L.CHANNEL_TYPES, info.channel_type),
                "circuit": str(L.CIRCUITS[info.circuit]),
                "circuit_url": kb_url("circuit", info.circuit),
                **(extra or {}).get(key, {}),
            }
        )
    return rows


def gate_rows(gates: dict, hanging: Sequence[int]) -> list[dict]:
    hanging_set = set(hanging)
    return [
        {
            "number": int(g),
            "url": kb_url("gate", int(g)),
            "sources": sources,
            "hanging": int(g) in hanging_set,
        }
        for g, sources in sorted(gates.items(), key=lambda item: int(item[0]))
    ]


def circuitry_rows(circuitry: dict) -> list[Attr]:
    return [
        Attr(str(L.CIRCUITS[group]), str(count), kb_url("circuit", group), key=group)
        for group, count in circuitry.items()
    ]


UNCERTAIN_LABELS = {
    "type": (lambda v: L.label(L.TYPES, v), lambda v: kb_url("type", v)),
    "authority": (lambda v: L.label(L.AUTHORITIES, v), lambda v: kb_url("authority", v)),
    "profile": (lambda v: str(L.profile_term(v)), lambda v: kb_url("profile", v)),
    "definition": (lambda v: L.label(L.DEFINITIONS, v), lambda v: kb_url("definition", v)),
    "cross": (lambda v: v, lambda v: kb_url("cross", v)),
    "variables": (lambda v: v, lambda v: kb_url("variable", "determination")),
}


def uncertainty_rows(uncertainty: dict | None) -> list[Uncertain]:
    if not uncertainty:
        return []
    titles = {
        "type": _("Tip"),
        "authority": _("Otorite"),
        "profile": _("Profil"),
        "definition": _("Tanım"),
        "cross": _("Enkarnasyon haçı"),
        "variables": _("Değişkenler"),
    }
    rows = []
    for key, title in titles.items():
        options = uncertainty["attributes"].get(key, [])
        if len(options) < 2:
            continue
        to_label, to_url = UNCERTAIN_LABELS[key]
        rows.append(
            Uncertain(
                str(title),
                [
                    {"value": to_label(o["value"]), "url": to_url(o["value"]), "share_pct": _pct(o["share"])}
                    for o in options
                ],
            )
        )
    return rows


def changing_activations(uncertainty: dict | None) -> list[dict]:
    if not uncertainty:
        return []
    sides = {"p": _("Kişilik"), "d": _("Tasarım")}
    out = []
    for key, sequence in uncertainty.get("changing_activations", {}).items():
        side, _sep, body = key.partition(":")
        out.append({"side": sides.get(side, side), "body": L.label(L.PLANETS, body), "sequence": sequence})
    return out


def birth_facts(person) -> list[Attr]:
    """What we computed from, shown on every chart so users can check it."""
    facts = [Attr(_("Doğum tarihi"), f"{person.birth_date:%d.%m.%Y}")]
    if person.time_accuracy == TimeAccuracy.UNKNOWN:
        facts.append(Attr(_("Doğum saati"), _("bilinmiyor (öğlen 12:00 ile hesaplandı)")))
    else:
        note = ""
        if person.time_accuracy == TimeAccuracy.APPROX:
            note = _("yaklaşık, ±%(minutes)s dakika") % {"minutes": person.time_window_minutes or 60}
        facts.append(Attr(_("Doğum saati"), f"{person.birth_time:%H:%M}", note=note))
    facts.append(Attr(_("Doğum yeri"), person.place_label))
    status_note = {
        LocalTimeStatus.LMT: _("yerel ortalama saat (boylamdan hesaplandı)"),
        LocalTimeStatus.MANUAL_OFFSET: _("elle girilen UTC farkı"),
        LocalTimeStatus.AMBIGUOUS_RESOLVED: _("yaz saati geçişinde seçilen saat"),
    }.get(person.local_time_status, "")
    facts.append(
        Attr(
            _("Hesaplanan an (UTC)"),
            f"{person.birth_utc:%d.%m.%Y %H:%M} · {format_offset(person.utc_offset_minutes)}",
            note=str(status_note),
        )
    )
    return facts


# --- chart contexts ------------------------------------------------------------------


def personal_context(member: ChartMember, design: PersonDesign) -> dict:
    a = design.analysis
    return {
        "person": member.person,
        "design": design,
        "headline": headline(a),
        "birth_facts": birth_facts(member.person),
        "variables_notation": a["variables"]["notation"],
        "variables": variables_rows(a["variables"]),
        "activations": activation_rows(design.activations),
        "centers": center_rows(a["centers"]),
        "channels": channel_rows(a["channels"]),
        "gates": gate_rows(a["gates"], a["hanging_gates"]),
        "hanging_count": len(a["hanging_gates"]),
        "bridge_gates": [{"number": g, "url": kb_url("gate", g)} for g in a.get("bridge_gates", [])],
        "circuitry": circuitry_rows(a["circuitry"]),
        "uncertain": uncertainty_rows(design.uncertainty),
        "changing": changing_activations(design.uncertainty),
        "time_certain": design.time_certain,
        "design_utc": design.design_utc,
        "bodygraph_state": state_from_topology(a),
    }


def composite_context(pairs: Sequence[tuple[ChartMember, PersonDesign]], result: dict) -> dict:
    people = [
        {"member": m, "token": f"m{i + 1}", "type": type_label(d.analysis), "type_url": kb_url("type", d.analysis["type"]),
         "profile": d.analysis["profile"], "profile_url": kb_url("profile", d.analysis["profile"])}
        for i, (m, d) in enumerate(pairs)
    ]  # fmt: skip
    names = {"A": pairs[0][0].person.name, "B": pairs[1][0].person.name}
    groups = []
    for kind, term in L.CONNECTIONS.items():
        items = [c for c in result["connections"] if c["kind"] == kind]
        extra = {
            c["channel"]: {
                "holder": names.get(c.get("holder") or "", ""),
                "other_gates": c.get("other_gates", []),
            }
            for c in items
        }
        groups.append(
            {
                "key": kind,
                "label": str(term),
                "url": kb_url("glossary", kind),
                "channels": channel_rows([{"key": c["channel"]} for c in items], extra),
            }
        )
    return {
        "people": people,
        "groups": groups,
        "counts": result["counts"],
        "composite_type": L.label(L.TYPES, result["composite_type"]),
        "composite_type_url": kb_url("type", result["composite_type"]),
        "connection_theme": result["connection_theme"],
        "centers": center_rows(result["centers"]),
        "bodygraph_state": state_from_topology(result),
    }


def penta_state(result: dict) -> dict:
    """Penta gates coloured by the members who carry them (m1…m5)."""
    gates = {g: [f"m{i + 1}" for i in idx][:2] for g, idx in result["gates"].items() if idx}
    channels = [c["channel"] for c in result["channels"] if c["defined"]]
    defined = {c for key in channels for c in channels_by_key()[key].centers}
    centers = {c: ("defined" if c in defined else "undefined") for c in ("g", "throat", "sacral")}
    return {"gates": gates, "centers": centers, "channels": channels}


def penta_context(pairs: Sequence[tuple[ChartMember, PersonDesign]], result: dict) -> dict:
    members = [
        {"member": m, "token": f"m{i + 1}", "role": m.get_role_display(), "type": type_label(d.analysis),
         "type_url": kb_url("type", d.analysis["type"])}
        for i, (m, d) in enumerate(pairs)
    ]  # fmt: skip
    names = [m.person.name for m, _d in pairs]
    channels = []
    for c in result["channels"]:
        a, b = c["gates"]
        channels.append(
            {
                "key": c["channel"],
                "url": kb_url("channel", c["channel"]),
                "zone": L.label(L.PENTA_ZONES, c["zone"]),
                "defined": c["defined"],
                "gates": [
                    {
                        "number": g,
                        "url": kb_url("gate", g),
                        "carriers": [names[i] for i in result["gates"][str(g)]],
                    }
                    for g in (a, b)
                ],
                "held_by_one": [names[i] for i in c["held_by_one"]],
            }
        )
    return {
        "members": members,
        "channels": channels,
        "gaps": [{"number": g, "url": kb_url("gate", g)} for g in result["gaps"]],
        "defined_channels": result["defined_channels"],
        "total_channels": len(PENTA_CHANNELS),
        "upper_complete": result["upper_complete"],
        "lower_complete": result["lower_complete"],
        "bodygraph_state": penta_state(result),
    }


def chart_context(chart: Chart, pairs: Sequence[tuple[ChartMember, PersonDesign]]) -> dict:
    if chart.kind == "personal":
        return personal_context(*pairs[0])
    if chart.kind == "composite":
        return composite_context(pairs, chart.result)
    return penta_context(pairs, chart.result)

"""The site's own interpretation texts, for the assistant.

Chart results carry each item's one-line keynote; ``read`` returns the fuller text of the
items Claude asks for, by key. Drafts stay out, as they do on the site. Keys:

* Human Design: ``hd:<section>:<key>`` with the sections in :data:`HD_SECTIONS`
  (``hd:type:generator``, ``hd:channel:34-20``, ``hd:gate:34``, ``hd:profile:3/5``…) and
  ``hd:gate_line:34.3`` for one line of a gate.
* Astrology: ``astro:`` and any reading-text key (``astro:in_sign:sun:taurus``,
  ``astro:in_house:moon:4``, ``astro:pair:sun:moon:soft``, ``astro:syn_pair:moon:venus:soft``…).
"""

from __future__ import annotations

from collections.abc import Iterable

from cosmocritica.kb.models import KBStatus
from cosmocritica.modules.astrology.models import AstroText
from cosmocritica.modules.humandesign.models import kb as hd

HD_SECTIONS = {
    "type": hd.HDType,
    "authority": hd.Authority,
    "profile": hd.Profile,
    "definition": hd.DefinitionType,
    "center": hd.Center,
    "channel": hd.Channel,
    "gate": hd.Gate,
    "line": hd.LineArchetype,
    "cross": hd.IncarnationCross,
    "variable": hd.Variable,
    "planet": hd.Planet,
    "circuit": hd.Circuit,
}
#: Extra text columns some sections have, with the label Claude sees.
HD_EXTRA_FIELDS = {
    "center": (
        ("not_self_question", "benlik_disi_sorusu"),
        ("defined_md", "tanimli_oldugunda"),
        ("undefined_md", "tanimsiz_oldugunda"),
        ("open_md", "tamamen_acik_oldugunda"),
    ),
    "type": (("strategy_md", "strateji"), ("signature_md", "imza"), ("not_self_md", "benlik_disi")),
}
MAX_KEYS = 20
MAX_BODY_CHARS = 4000


def _ready(queryset):
    return queryset.exclude(status=KBStatus.DRAFT)


def hd_keynotes(section: str, keys: Iterable[str]) -> dict[str, str]:
    """``{key: keynote}`` for one Human Design section (missing or draft rows left out)."""
    model = HD_SECTIONS[section]
    rows = _ready(model.objects.filter(key__in=[str(k) for k in keys])).only("key", "keynote")
    return {row.key: row.keynote for row in rows if row.keynote}


def hd_titles(section: str, keys: Iterable[str]) -> dict[str, str]:
    """``{key: title}``; titles are structural (channel and gate names), so drafts count."""
    model = HD_SECTIONS[section]
    return dict(model.objects.filter(key__in=[str(k) for k in keys]).values_list("key", "title"))


def astro_keynotes(keys: Iterable[str]) -> dict[str, str]:
    rows = _ready(AstroText.objects.filter(key__in=list(keys))).only("key", "keynote")
    return {row.key: row.keynote for row in rows if row.keynote}


def _entry(row, key: str) -> dict:
    out = {"key": key, "title": row.title, "keynote": row.keynote, "summary": row.summary}
    if row.body_md:
        out["text"] = row.body_md[:MAX_BODY_CHARS]
    if row.status == KBStatus.REVIEW:
        out["status"] = "editör incelemesinde"
    return {k: v for k, v in out.items() if v}


def _hd(section: str, ident: str, key: str) -> dict | None:
    if section == "gate_line":
        gate, _, line = ident.partition(".")
        if not (gate.isdigit() and line.isdigit()):
            return None
        row = _ready(hd.GateLine.objects.filter(gate__number=int(gate), line=int(line))).first()
        return _entry(row, key) if row else None
    model = HD_SECTIONS.get(section)
    row = _ready(model.objects.filter(key=ident)).first() if model else None
    if row is None:
        return None
    out = _entry(row, key)
    for field, label in HD_EXTRA_FIELDS.get(section, ()):
        if value := getattr(row, field):
            out[label] = value[:MAX_BODY_CHARS]
    return out


def _astro(ident: str, key: str) -> dict | None:
    row = _ready(AstroText.objects.filter(key=ident)).first()
    if row is None:
        return None
    out = _entry(row, key)
    if row.toward:
        out["yonelmeniz_gerekenler"] = row.toward
    if row.release:
        out["birakmaniz_gerekenler"] = row.release
    if ident.startswith(("syn_pair:", "syn_house:")):
        out["not"] = "{a} ve {b} iki kişinin adının yerini tutar (anahtarın açıklamasına bakın)."
    return out


def read(keys: list[str]) -> list[dict]:
    """The texts for these keys, in order; unknown or unpublished ones say so."""
    out = []
    for key in dict.fromkeys(k.strip() for k in keys[:MAX_KEYS] if k.strip()):
        system, _, rest = key.partition(":")
        found = None
        if system == "hd":
            section, _, ident = rest.partition(":")
            found = _hd(section, ident, key)
        elif system == "astro":
            found = _astro(rest, key)
        out.append(found or {"key": key, "error": "Bu anahtar için yayına hazır bir metin yok."})
    return out

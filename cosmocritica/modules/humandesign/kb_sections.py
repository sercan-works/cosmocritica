"""Knowledge-base sections: URL segment, model and how an engine key becomes a slug.

``kb_url("gate", 34)`` → ``/human-design/bilgi-bankasi/kapilar/34/``. Pure string work,
no query: the structure sync guarantees a row exists for every engine key.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django.urls import NoReverseMatch, reverse
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from . import labels as L
from . import models as m


@dataclass(frozen=True)
class Section:
    key: str
    path: str | Promise  # URL segment (translatable)
    title: str | Promise
    model: type
    slug_of: Callable[[object], str]
    intro: str | Promise = ""
    slug_converter: str = "slug"


def _vocab(vocabulary: dict) -> Callable[[object], str]:
    return lambda key: vocabulary[key].slug


SECTIONS: dict[str, Section] = {
    s.key: s
    for s in (
        Section("type", _("tipler"), _("Tipler"), m.HDType, _vocab(L.TYPES)),
        Section("authority", _("otoriteler"), _("Otoriteler"), m.Authority, _vocab(L.AUTHORITIES)),
        Section("profile", _("profiller"), _("Profiller"), m.Profile, lambda k: str(k).replace("/", "-")),
        Section("center", _("merkezler"), _("Merkezler"), m.Center, _vocab(L.CENTERS)),
        Section("channel", _("kanallar"), _("Kanallar"), m.Channel, str),
        Section("gate", _("kapilar"), _("Kapılar"), m.Gate, lambda k: str(int(k))),
        Section("line", _("cizgiler"), _("Çizgiler"), m.LineArchetype, lambda k: str(int(k))),
        Section("definition", _("tanimlar"), _("Tanım türleri"), m.DefinitionType, _vocab(L.DEFINITIONS)),
        Section(
            "cross", _("enkarnasyon-haclari"), _("Enkarnasyon haçları"), m.IncarnationCross, L.cross_slug
        ),
        Section("cross-family", _("hac-aileleri"), _("Haç aileleri"), m.CrossFamily, str),
        Section("variable", _("degiskenler"), _("Değişkenler"), m.Variable, _vocab(L.VARIABLES)),
        Section("planet", _("gezegenler"), _("Gezegenler"), m.Planet, _vocab(L.PLANETS)),
        Section("circuit", _("devreler"), _("Devreler"), m.Circuit, _vocab(L.CIRCUITS)),
        Section("quarter", _("ceyrekler"), _("Çeyrekler"), m.Quarter, _vocab(L.QUARTERS)),
        Section("glossary", _("sozluk"), _("Sözlük"), m.GlossaryTerm, _vocab(L.GLOSSARY)),
    )
}


def kb_url(section: str, key, anchor: str = "") -> str:
    """Link to the KB page of an engine key; empty string if the key is unknown."""
    spec = SECTIONS.get(section)
    if spec is None or key in (None, ""):
        return ""
    try:
        url = reverse(f"humandesign:kb-{section}", args=[spec.slug_of(key)])
    except (KeyError, ValueError, NoReverseMatch):
        return ""
    return f"{url}#{anchor}" if anchor else url


def gate_line_url(gate: int, line: int) -> str:
    return kb_url("gate", gate, f"cizgi-{line}")


def variable_option_url(variable: str, option: str) -> str:
    return kb_url("variable", variable, option.replace("_", "-"))

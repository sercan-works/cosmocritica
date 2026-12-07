"""Human Design knowledge base.

Rows and their structural fields are created from ``engine/data`` by
``kb_structure.sync_structure()`` after every migrate; titles start as
placeholders and texts are written in the admin or seeded (``seed_hd_kb``).
"""

from __future__ import annotations

from typing import ClassVar

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from cosmocritica.kb.models import KBEntry, KBText


class HDEntry(KBEntry):
    #: URL section key: ``humandesign:kb-<section>`` (see ``kb_sections.SECTIONS``).
    section: ClassVar[str] = ""

    class Meta(KBEntry.Meta):
        abstract = True

    def get_absolute_url(self) -> str:
        return reverse(f"humandesign:kb-{self.section}", args=[self.slug])


class Center(HDEntry):
    section = "center"
    groups = ArrayField(models.CharField(max_length=16), default=list, blank=True, verbose_name=_("gruplar"))
    biology = models.CharField(_("biyolojik karşılık"), max_length=200, blank=True)
    not_self_question = models.CharField(_("benlik-dışı sorusu"), max_length=300, blank=True)
    defined_md = models.TextField(_("tanımlı olduğunda"), blank=True)
    undefined_md = models.TextField(_("tanımsız olduğunda"), blank=True)
    open_md = models.TextField(_("tamamen açık olduğunda"), blank=True)

    class Meta(HDEntry.Meta):
        verbose_name = _("merkez")
        verbose_name_plural = _("merkezler")


class Quarter(HDEntry):
    section = "quarter"

    class Meta(HDEntry.Meta):
        verbose_name = _("çeyrek")
        verbose_name_plural = _("çeyrekler")


class Circuit(HDEntry):
    section = "circuit"
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children", editable=False
    )
    is_group = models.BooleanField(_("devre grubu"), default=False, editable=False)

    class Meta(HDEntry.Meta):
        verbose_name = _("devre")
        verbose_name_plural = _("devreler")


class Planet(HDEntry):
    section = "planet"
    symbol = models.CharField(_("sembol"), max_length=4, blank=True, editable=False)

    class Meta(HDEntry.Meta):
        verbose_name = _("gezegen")
        verbose_name_plural = _("gezegenler")


class Gate(HDEntry):
    section = "gate"
    number = models.PositiveSmallIntegerField(_("numara"), unique=True, editable=False)
    center = models.ForeignKey(Center, on_delete=models.PROTECT, related_name="gates", editable=False)
    quarter = models.ForeignKey(Quarter, on_delete=models.PROTECT, related_name="gates", editable=False)
    wheel_index = models.PositiveSmallIntegerField(_("çarktaki sıra"), editable=False)
    iching_name = models.CharField(_("I Ching adı"), max_length=120, blank=True)
    penta_family_keynote = models.CharField(_("aile pentasındaki rolü"), max_length=300, blank=True)
    penta_business_keynote = models.CharField(_("iş pentasındaki rolü"), max_length=300, blank=True)

    class Meta(HDEntry.Meta):
        verbose_name = _("kapı")
        verbose_name_plural = _("kapılar")
        ordering = ["number"]


class GateLine(KBText):
    gate = models.ForeignKey(Gate, on_delete=models.CASCADE, related_name="lines", editable=False)
    line = models.PositiveSmallIntegerField(_("çizgi"), editable=False)
    exalted = models.ForeignKey(
        Planet, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", editable=False
    )
    detriment = models.ForeignKey(
        Planet, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", editable=False
    )

    class Meta:
        verbose_name = _("kapı çizgisi")
        verbose_name_plural = _("kapı çizgileri")
        ordering = ["gate__number", "line"]
        constraints = [models.UniqueConstraint(fields=["gate", "line"], name="unique_gate_line")]

    @property
    def key(self) -> str:
        return f"{self.gate.number}.{self.line}"

    @property
    def anchor(self) -> str:
        return f"cizgi-{self.line}"

    def get_absolute_url(self) -> str:
        return f"{self.gate.get_absolute_url()}#{self.anchor}"


class Channel(HDEntry):
    section = "channel"
    gate_a = models.ForeignKey(Gate, on_delete=models.PROTECT, related_name="+", editable=False)
    gate_b = models.ForeignKey(Gate, on_delete=models.PROTECT, related_name="+", editable=False)
    channel_type = models.CharField(_("kanal türü"), max_length=24, editable=False)
    circuit = models.ForeignKey(Circuit, on_delete=models.PROTECT, related_name="channels", editable=False)
    penta_family_keynote = models.CharField(_("aile pentasındaki rolü"), max_length=300, blank=True)
    penta_business_keynote = models.CharField(_("iş pentasındaki rolü"), max_length=300, blank=True)

    class Meta(HDEntry.Meta):
        verbose_name = _("kanal")
        verbose_name_plural = _("kanallar")


class HDType(HDEntry):
    section = "type"
    population_pct = models.DecimalField(_("nüfustaki oranı (%)"), max_digits=4, decimal_places=1, null=True)
    aura = models.CharField(_("aura"), max_length=200, blank=True)
    strategy_md = models.TextField(_("strateji"), blank=True)
    signature_md = models.TextField(_("imza"), blank=True)
    not_self_md = models.TextField(_("benlik-dışı tema"), blank=True)

    class Meta(HDEntry.Meta):
        verbose_name = _("tip")
        verbose_name_plural = _("tipler")


class Authority(HDEntry):
    section = "authority"
    center = models.ForeignKey(
        Center, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", editable=False
    )
    population_pct = models.DecimalField(_("nüfustaki oranı (%)"), max_digits=4, decimal_places=1, null=True)

    class Meta(HDEntry.Meta):
        verbose_name = _("otorite")
        verbose_name_plural = _("otoriteler")


class LineArchetype(HDEntry):
    section = "line"
    line = models.PositiveSmallIntegerField(_("çizgi"), unique=True, editable=False)

    class Meta(HDEntry.Meta):
        verbose_name = _("çizgi arketipi")
        verbose_name_plural = _("çizgi arketipleri")
        ordering = ["line"]


class Profile(HDEntry):
    section = "profile"
    personality_line = models.PositiveSmallIntegerField(_("kişilik çizgisi"), editable=False)
    design_line = models.PositiveSmallIntegerField(_("tasarım çizgisi"), editable=False)
    angle = models.CharField(_("açı"), max_length=1, editable=False)
    group = models.CharField(_("kader grubu"), max_length=16, editable=False)

    class Meta(HDEntry.Meta):
        verbose_name = _("profil")
        verbose_name_plural = _("profiller")


class DefinitionType(HDEntry):
    section = "definition"

    class Meta(HDEntry.Meta):
        verbose_name = _("tanım türü")
        verbose_name_plural = _("tanım türleri")


class Variable(HDEntry):
    section = "variable"

    class Meta(HDEntry.Meta):
        verbose_name = _("değişken")
        verbose_name_plural = _("değişkenler")


class VariableOption(KBText):
    """One colour (or tone) value of a variable, shown as a section of the variable's page."""

    variable = models.ForeignKey(Variable, on_delete=models.CASCADE, related_name="options", editable=False)
    key = models.CharField(_("anahtar"), max_length=24, editable=False)
    number = models.PositiveSmallIntegerField(_("renk / ton"), editable=False)

    class Meta:
        verbose_name = _("değişken seçeneği")
        verbose_name_plural = _("değişken seçenekleri")
        ordering = ["variable__order", "number"]
        constraints = [models.UniqueConstraint(fields=["variable", "key"], name="unique_variable_option")]

    @property
    def anchor(self) -> str:
        return slugify(self.key.replace("_", "-"))

    def get_absolute_url(self) -> str:
        return f"{self.variable.get_absolute_url()}#{self.anchor}"


class CrossFamily(HDEntry):
    section = "cross-family"
    angle = models.CharField(_("açı"), max_length=1, editable=False)
    source_name = models.CharField(_("kaynaktaki adı"), max_length=80, editable=False)

    class Meta(HDEntry.Meta):
        verbose_name = _("haç ailesi")
        verbose_name_plural = _("haç aileleri")


class IncarnationCross(HDEntry):
    section = "cross"
    family = models.ForeignKey(CrossFamily, on_delete=models.PROTECT, related_name="crosses", editable=False)
    angle = models.CharField(_("açı"), max_length=1, editable=False)
    number = models.PositiveSmallIntegerField(_("numara"), null=True, blank=True, editable=False)
    p_sun = models.PositiveSmallIntegerField(_("kişilik Güneş"), editable=False)
    p_earth = models.PositiveSmallIntegerField(_("kişilik Dünya"), editable=False)
    d_sun = models.PositiveSmallIntegerField(_("tasarım Güneş"), editable=False)
    d_earth = models.PositiveSmallIntegerField(_("tasarım Dünya"), editable=False)
    source_name = models.CharField(_("kaynaktaki adı"), max_length=80, editable=False)

    class Meta(HDEntry.Meta):
        verbose_name = _("enkarnasyon haçı")
        verbose_name_plural = _("enkarnasyon haçları")

    @property
    def gates(self) -> tuple[int, int, int, int]:
        return (self.p_sun, self.p_earth, self.d_sun, self.d_earth)


class GlossaryTerm(HDEntry):
    section = "glossary"

    class Meta(HDEntry.Meta):
        verbose_name = _("sözlük terimi")
        verbose_name_plural = _("sözlük")
        ordering = ["title"]

"""Translatable KB columns (modeltranslation adds ``<field>_tr`` / ``<field>_en``)."""

from modeltranslation.translator import TranslationOptions, register

from cosmocritica.kb.models import ENTRY_TEXT_FIELDS, TEXT_FIELDS

from . import models as m


class EntryOptions(TranslationOptions):
    fields = ENTRY_TEXT_FIELDS


class TextOptions(TranslationOptions):
    fields = TEXT_FIELDS


@register(m.Center)
class CenterOptions(TranslationOptions):
    fields = (*ENTRY_TEXT_FIELDS, "biology", "not_self_question", "defined_md", "undefined_md", "open_md")


@register(m.Gate)
class GateOptions(TranslationOptions):
    fields = (*ENTRY_TEXT_FIELDS, "iching_name", "penta_family_keynote", "penta_business_keynote")


@register(m.Channel)
class ChannelOptions(TranslationOptions):
    fields = (*ENTRY_TEXT_FIELDS, "penta_family_keynote", "penta_business_keynote")


@register(m.HDType)
class HDTypeOptions(TranslationOptions):
    fields = (*ENTRY_TEXT_FIELDS, "aura", "strategy_md", "signature_md", "not_self_md")


for model in (
    m.Quarter,
    m.Circuit,
    m.Planet,
    m.Authority,
    m.LineArchetype,
    m.Profile,
    m.DefinitionType,
    m.Variable,
    m.CrossFamily,
    m.IncarnationCross,
    m.GlossaryTerm,
):
    register(model)(type(f"{model.__name__}Options", (EntryOptions,), {}))

for model in (m.GateLine, m.VariableOption):
    register(model)(type(f"{model.__name__}Options", (TextOptions,), {}))

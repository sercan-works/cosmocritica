"""Translatable reading-text columns (modeltranslation adds ``<field>_tr`` / ``<field>_en``)."""

from modeltranslation.translator import TranslationOptions, register

from cosmocritica.kb.models import TEXT_FIELDS

from .models import AstroText


@register(AstroText)
class AstroTextOptions(TranslationOptions):
    fields = TEXT_FIELDS

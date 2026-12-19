"""Translatable reading-text columns (modeltranslation adds ``<field>_tr`` / ``<field>_en``)."""

from modeltranslation.translator import TranslationOptions, register

from cosmocritica.kb.models import TEXT_FIELDS

from .models import NODE_LIST_FIELDS, AstroText


@register(AstroText)
class AstroTextOptions(TranslationOptions):
    fields = (*TEXT_FIELDS, *NODE_LIST_FIELDS)

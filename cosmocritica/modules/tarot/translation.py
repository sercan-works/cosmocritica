"""Translatable tarot text columns (modeltranslation adds ``<field>_tr`` / ``<field>_en``)."""

from modeltranslation.translator import TranslationOptions, register

from cosmocritica.kb.models import ENTRY_TEXT_FIELDS, TEXT_FIELDS

from .models import TarotCard, TarotText

KEYWORD_FIELDS = ("upright_keywords", "reversed_keywords")


@register(TarotCard)
class TarotCardOptions(TranslationOptions):
    fields = (*ENTRY_TEXT_FIELDS, *KEYWORD_FIELDS)


@register(TarotText)
class TarotTextOptions(TranslationOptions):
    fields = TEXT_FIELDS

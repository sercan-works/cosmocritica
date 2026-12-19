"""Helpers every module's KB seed shares: which columns it may write and who owns a row's text.

A seed stores ``source_hash`` (the hash of a row's texts in the default language) after
writing. If the live texts no longer match it, an editor changed them in the admin and
the seed leaves the row alone.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

from django.conf import settings
from modeltranslation.translator import translator


def lang() -> str:
    return settings.MODELTRANSLATION_DEFAULT_LANGUAGE


def text_fields(model) -> tuple[str, ...]:
    """The model's translatable text fields (the ones the seed may write)."""
    return tuple(sorted(translator.get_options_for_model(model).all_fields))


def text_hash(obj, fields: Iterable[str]) -> str:
    payload = {f: getattr(obj, f"{f}_{lang()}") or "" for f in fields}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

"""Turkish-aware search folding.

Turkish has dotted/dotless i pairs (İ/i, I/ı) that plain ``str.lower()`` gets
wrong ("İ".lower() → "i̇", "I".lower() → "i"). Users also type without
diacritics ("kadikoy", "izmır"). ``tr_fold`` maps every variant to the same key.
"""

import re
import unicodedata

from anyascii import anyascii

_SPACES = re.compile(r"[^a-z0-9]+")


def tr_fold(text: str) -> str:
    text = text.replace("İ", "i").replace("I", "ı").lower()
    folded = anyascii(text).lower()
    return _SPACES.sub(" ", folded).strip()


def is_latin(text: str) -> bool:
    """True if every letter is Latin script (filters CJK/Cyrillic alternate names)."""
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and all("LATIN" in unicodedata.name(ch, "") for ch in letters)

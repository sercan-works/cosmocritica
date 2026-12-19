"""Case endings on people's names, by Turkish vowel harmony ("Ayşe’nin", "Mehmet’e").

Readings that name people are written with placeholders such as ``{a:nin}``; this
module picks the right ending for whatever name was entered. A proper noun takes its
ending after an apostrophe and keeps its last consonant unchanged ("Mehmet’e", not
"Mehmed’e"). The case is named by its front-vowel form:

======  =============  ==================  =================
case    meaning        after a vowel       after a consonant
======  =============  ==================  =================
nin     genitive       Ayşe’nin, Ali’nin   Mehmet’in, Can’ın
i       accusative     Ayşe’yi             Mehmet’i
e       dative         Ayşe’ye             Mehmet’e
de      locative       Ayşe’de             Mehmet’te, Can’da
den     ablative       Ayşe’den            Mehmet’ten
le      instrumental   Ayşe’yle            Mehmet’le
======  =============  ==================  =================

Harmony follows the last vowel; a name without one ("Ş.") is read as front. Loanword
exceptions ("Kemal’in", "saat’in") follow the rule, not the exception.
"""

from __future__ import annotations

APOSTROPHE = "’"
CASES: tuple[str, ...] = ("nin", "i", "e", "de", "den", "le")

_BACK = frozenset("aıouâû")
_FRONT = frozenset("eiöüî")
_VOWELS = _BACK | _FRONT
_ROUNDED = frozenset("ouöüû")
#: After these the d of -de/-den hardens to t ("Mehmet’te").
_VOICELESS = frozenset("fstkçşhp")


def _lower(text: str) -> str:
    return text.replace("I", "ı").replace("İ", "i").lower()


def _sound(name: str) -> tuple[bool, bool, bool, str]:
    """``(back, rounded, ends in a vowel, last letter)`` of the name's last word."""
    letters = [c for c in _lower(name) if c.isalpha()]
    last = letters[-1] if letters else ""
    vowel = next((c for c in reversed(letters) if c in _VOWELS), "e")
    return vowel in _BACK, vowel in _ROUNDED, last in _VOWELS, last


def ending(name: str, case: str) -> str:
    """The ending alone, apostrophe included: ``ending("Ayşe", "nin") == "’nin"``."""
    back, rounded, after_vowel, last = _sound(name)
    four = ("u" if rounded else "ı") if back else ("ü" if rounded else "i")
    two = "a" if back else "e"
    d = "t" if last in _VOICELESS else "d"
    if case == "nin":
        body = f"n{four}n" if after_vowel else f"{four}n"
    elif case == "i":
        body = f"y{four}" if after_vowel else four
    elif case == "e":
        body = f"y{two}" if after_vowel else two
    elif case == "de":
        body = f"{d}{two}"
    elif case == "den":
        body = f"{d}{two}n"
    elif case == "le":
        body = f"yl{two}" if after_vowel else f"l{two}"
    else:
        raise ValueError(f"unknown case {case!r}")
    return APOSTROPHE + body


def inflect(name: str, case: str | None = None) -> str:
    """The name with its case ending; the bare name when ``case`` is None."""
    name = name.strip()
    return name if case is None else name + ending(name, case)

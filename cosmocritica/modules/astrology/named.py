"""Reading texts that name the two people of a synastry: ``{a}``, ``{b:e}``…

``{a}`` and ``{b}`` stand for the two names; after a colon comes a case ending from
:mod:`cosmocritica.core.turkish` (``{a:nin}`` → "Ayşe’nin", ``{b:e}`` → "Mehmet’e").
Outside Turkish the genitive becomes "’s" and the other cases leave the name bare.
"""

from __future__ import annotations

import re

from django.utils.translation import get_language

from cosmocritica.core.turkish import APOSTROPHE, CASES, inflect

PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
_VALID = re.compile(rf"^(?P<who>a|b)(?::(?P<case>{'|'.join(CASES)}))?$")
SIDES = ("a", "b")


def problems(text: str, *, named: bool) -> list[str]:
    """Placeholders an editor got wrong; any placeholder at all when ``named`` is False."""
    found = PLACEHOLDER.findall(text)
    if not named:
        return [f"{{{token}}}" for token in found]
    return [f"{{{token}}}" for token in found if not _VALID.match(token)]


def _name(name: str, case: str | None) -> str:
    if (get_language() or "tr").startswith("tr"):
        return inflect(name, case)
    return f"{name}{APOSTROPHE}s" if case == "nin" else name


def fill(text: str, names: dict[str, str]) -> str:
    """``text`` with each valid placeholder replaced; anything else is left as written."""

    def replace(match: re.Match) -> str:
        valid = _VALID.match(match.group(1))
        if valid is None:
            return match.group(0)
        return _name(names[valid["who"]], valid["case"])

    return PLACEHOLDER.sub(replace, text)

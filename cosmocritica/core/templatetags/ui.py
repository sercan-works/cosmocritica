"""UI helpers shared by every page: icons from the sprite and the "current section" test."""

from django import template
from django.utils.html import format_html

register = template.Library()

#: Symbols defined in templates/partials/icons.html (id="i-<name>").
ICONS = frozenset(
    {
        "arrow", "astrology", "celtic", "close", "composite", "humandesign", "menu", "natal",
        "penta", "personal", "relationship", "spark", "synastry", "tarot", "tarot-daily",
        "three", "transit", "user",
    }
)  # fmt: skip


@register.simple_tag
def icon(name: str, css_class: str = ""):
    """{% icon "natal" "size-8" %}: an inline reference to a sprite symbol (decorative)."""
    symbol = name if name in ICONS else "spark"
    return format_html(
        '<svg class="icon {}" aria-hidden="true" focusable="false"><use href="#i-{}"></use></svg>',
        css_class,
        symbol,
    )


@register.filter
def in_section(path: str, prefix: str | None) -> bool:
    """True when ``path`` is ``prefix`` or below it (the home page is never a section)."""
    return bool(prefix) and prefix != "/" and str(path).startswith(str(prefix))

import secrets

from django import template
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

from ..wheel.svg import render_wheel

register = template.Library()


@register.simple_tag
def natal_wheel(
    result,
    names=None,
    titles=None,
    prefix: str = "",
    title: str = "",
    css_class: str = "",
    outer=None,
    aspects=None,
    a_side: str = "inner",
    outer_titles=None,
):
    """{% natal_wheel result wheel_names wheel_titles prefix="chart" title=person.name %} — CSP-safe SVG.

    Bi-wheel: add ``outer=transits aspects=transits.aspects a_side="outer" outer_titles=…``.
    """
    return mark_safe(
        render_wheel(
            result,
            outer=outer,
            aspects=aspects,
            a_side=a_side,
            prefix=prefix or f"wh{secrets.token_hex(3)}",
            title=title or _("Doğum haritası çarkı"),
            names=names,
            body_titles=titles,
            outer_titles=outer_titles,
            css_class=css_class,
        )
    )

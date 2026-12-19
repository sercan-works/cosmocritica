import secrets

from django import template
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

from ..wheel.svg import render_wheel

register = template.Library()


@register.simple_tag
def natal_wheel(result, names=None, titles=None, prefix: str = "", title: str = "", css_class: str = ""):
    """{% natal_wheel result wheel_names wheel_titles prefix="chart" title=person.name %} — CSP-safe SVG."""
    return mark_safe(
        render_wheel(
            result,
            prefix=prefix or f"wh{secrets.token_hex(3)}",
            title=title or _("Doğum haritası çarkı"),
            names=names,
            body_titles=titles,
            css_class=css_class,
        )
    )

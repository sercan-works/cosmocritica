import secrets

from django import template
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

from ..bodygraph.svg import render_svg

register = template.Library()


@register.simple_tag
def bodygraph(state=None, prefix: str = "", title: str = "", css_class: str = ""):
    """{% bodygraph state prefix="hero" title="Ayşe" %} — server-rendered, CSP-safe SVG."""
    return mark_safe(
        render_svg(
            state,
            prefix=prefix or f"bg{secrets.token_hex(3)}",
            title=title or _("Bodygraph"),
            css_class=css_class,
        )
    )

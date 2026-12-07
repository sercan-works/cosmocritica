from django import template
from django.utils.safestring import mark_safe

from cosmocritica.charts.models import Chart

register = template.Library()


@register.simple_tag(takes_context=True)
def unclaimed_chart_count(context) -> int:
    """Charts this browser made without an account; they move into the account on sign-in."""
    request = context.get("request")
    if request is None or request.user.is_authenticated:
        return 0
    return Chart.objects.owned_by(request).count()


@register.simple_tag(takes_context=True)
def nav_current(context, url: str, section: str = "") -> str:
    """``aria-current="page"`` for the panel menu item of the page being shown."""
    request = context.get("request")
    current = (section and context.get("section") == section) or (request is not None and request.path == url)
    return mark_safe('aria-current="page"') if current else ""

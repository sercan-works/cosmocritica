"""``{% assistant_chart_button chart %}``: the chart page's way into the assistant."""

from django import template
from django.urls import reverse

from .. import chat, focus

register = template.Library()


@register.inclusion_tag("assistant/partials/chart_button.html", takes_context=True)
def assistant_chart_button(context, chart):
    """Only on the permitted owner's own charts of a kind the assistant reads."""
    request = context.get("request")
    user = getattr(request, "user", None)
    show = bool(
        user is not None
        and user.is_authenticated
        and chart.owner_id == user.pk
        and focus.supports(chart)
        and chat.can_use(user)
    )
    url = f"{reverse('assistant:index')}?harita={chart.public_id}" if show else ""
    return {"show": show, "url": url}

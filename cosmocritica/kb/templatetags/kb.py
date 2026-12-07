from django import template
from django.utils.safestring import mark_safe

from cosmocritica.core.markdown import render_markdown

register = template.Library()


@register.filter
def markdown(source: str) -> str:
    """Owner-written Markdown → sanitised HTML (nh3 allow-list; raw HTML is never passed through)."""
    return mark_safe(render_markdown(source or ""))  # output is sanitised by nh3

import hashlib

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.csp import CSP
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csp import csp_override
from django.views.decorators.http import require_GET

from .models import SiteTheme
from .services import css_for

IMMUTABLE = "public, max-age=31536000, immutable"


@require_GET
def theme_css(request, slug, version):
    """Versioned theme stylesheet: the URL changes on every save, so it can be cached forever."""
    found = css_for(slug)
    if found is None:
        raise Http404
    css, current = found
    if version != current:
        response = redirect("theming:css", slug=slug, version=current)
        response["Cache-Control"] = "public, max-age=60"
        return response
    etag = '"' + hashlib.sha256(css.encode()).hexdigest()[:20] + '"'
    if request.headers.get("If-None-Match") == etag:
        response = HttpResponse(status=304)
    else:
        response = HttpResponse(css, content_type="text/css; charset=utf-8")
    response["ETag"] = etag
    response["Cache-Control"] = IMMUTABLE
    return response


@staff_member_required
@xframe_options_sameorigin
@csp_override({**settings.SECURE_CSP, "frame-ancestors": [CSP.SELF]})
def preview(request, slug):
    """Sample page rendered with a theme; the admin colour pickers update it live via postMessage."""
    theme = SiteTheme.objects.filter(slug=slug).first()
    if theme is None:
        raise Http404
    from cosmocritica.modules.humandesign.bodygraph.demo import personal_state

    context = {"preview_theme": theme, "theme_css_url": theme.css_url(), "demo_state": personal_state()}
    return render(request, "theming/preview.html", context)

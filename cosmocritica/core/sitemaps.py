"""``/sitemap.xml`` and ``/robots.txt``.

The sitemap lists the public landing pages (home, chart pickers, module indexes, published
legal texts) plus whatever each enabled module contributes through its registry
``sitemaps`` hook. Private pages (charts, panel, account) are never listed and are
disallowed in robots.txt.
"""

from __future__ import annotations

from django.contrib.sitemaps import Sitemap
from django.contrib.sitemaps import views as sitemap_views
from django.http import HttpResponse
from django.urls import NoReverseMatch, reverse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET

from .registry import registry

CACHE_SECONDS = 15 * 60


class PagesSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self) -> list[str]:
        from cosmocritica.legal.models import LegalDocument

        pages = [reverse("core:home"), reverse("charts:new")]
        for module in registry.enabled():
            pages.append(module.index_url())
            pages += [kind.create_url() for kind in sorted(module.chart_kinds, key=lambda k: k.order)]
        documents = LegalDocument.objects.filter(is_current=True, is_draft=False).order_by("kind")
        pages += [doc.get_absolute_url() for doc in documents]
        return list(dict.fromkeys(p for p in pages if p))

    def location(self, item: str) -> str:
        return item


def build_sitemaps() -> dict[str, Sitemap]:
    maps: dict[str, Sitemap] = {"pages": PagesSitemap()}
    for module in registry.enabled():
        if module.sitemap_factory:
            maps |= {f"{module.slug}-{name}": sm for name, sm in module.sitemap_factory().items()}
    return maps


@require_GET
@cache_page(CACHE_SECONDS)
def sitemap(request):
    return sitemap_views.sitemap(request, sitemaps=build_sitemaps())


def _section(path: str) -> str:
    """``/hesap/giris/`` → ``/hesap/``."""
    return "/" + path.strip("/").split("/", 1)[0] + "/"


def _private_paths() -> tuple[list[str], list[str]]:
    disallow = ["/api/", "/dev/"]
    allow = []
    for name, whole_section in (
        ("account_login", True),
        ("accounts:panel", True),
        ("charts:new", True),
        ("humandesign:kb-search", False),
    ):
        try:
            path = reverse(name)
        except NoReverseMatch:  # pragma: no cover - a module switched off
            continue
        disallow.append(_section(path) if whole_section else path)
    # The chart picker lives under the private chart URLs but is a public landing page.
    allow.append(reverse("charts:new"))
    return disallow, allow


@require_GET
@cache_page(CACHE_SECONDS)
def robots_txt(request):
    disallow, allow = _private_paths()
    lines = ["User-agent: *"]
    lines += [f"Allow: {path}" for path in allow]
    lines += [f"Disallow: {path}" for path in disallow]
    lines += ["", f"Sitemap: {request.build_absolute_uri(reverse('sitemap'))}", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")

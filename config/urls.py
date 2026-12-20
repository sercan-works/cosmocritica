"""Root URL configuration.

Public, translatable pages live inside ``i18n_patterns`` (Turkish has no prefix;
English will be served under /en/ later). Machine endpoints (API, health,
theme CSS) stay outside so their URLs never change with language.
"""

from allauth.account.decorators import secure_admin_login
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path
from django.utils.translation import gettext_lazy as _

from cosmocritica.core import sitemaps as core_sitemaps
from cosmocritica.core import views as core_views
from cosmocritica.modules.humandesign.views import dev as hd_dev

admin.site.site_header = "Cosmo Critica"
admin.site.site_title = "Cosmo Critica Yönetim"
admin.site.index_title = _("Genel bakış")
# Admin sign-in goes through allauth, so two-factor authentication and rate limits apply.
admin.site.login = secure_admin_login(admin.site.login)

urlpatterns = [
    path("saglik/", core_views.health, name="health"),
    path("robots.txt", core_sitemaps.robots_txt, name="robots"),
    path("sitemap.xml", core_sitemaps.sitemap, name="sitemap"),
    path(settings.ADMIN_URL_PREFIX, admin.site.urls),
    path("api/v1/geo/", include("cosmocritica.geo.urls")),
    path("api/v1/hd/", include("cosmocritica.modules.humandesign.api_urls")),
    path("tema/", include("cosmocritica.theming.urls")),
    path("dev/bodygraph/", hd_dev.dev_bodygraph, name="dev-bodygraph"),  # DEBUG only (404 otherwise)
]

urlpatterns += i18n_patterns(
    path(_("hesap/"), include("allauth.urls")),
    path(_("panel/"), include("cosmocritica.accounts.urls")),
    path(_("harita/"), include("cosmocritica.charts.urls")),
    path("human-design/", include("cosmocritica.modules.humandesign.urls")),
    path(_("astroloji/"), include("cosmocritica.modules.astrology.urls")),
    path("tarot/", include("cosmocritica.modules.tarot.urls")),
    path(_("asistan/"), include("cosmocritica.assistant.urls")),
    path("kvkk/", include("cosmocritica.legal.urls")),
    path("", include("cosmocritica.core.urls")),
    prefix_default_language=False,
)

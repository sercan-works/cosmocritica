from django.urls import include, path
from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _

from .kb_sections import SECTIONS
from .views import create, detail, kb

app_name = "humandesign"

kb_patterns = [
    path("", kb.kb_index, name="kb-index"),
    path(_("ara/"), kb.kb_search, name="kb-search"),
]
for key, spec in SECTIONS.items():
    kb_patterns += [
        path(format_lazy("{}/", spec.path), kb.kb_list, {"section": key}, name=f"kb-{key}-list"),
        path(format_lazy("{}/<slug:slug>/", spec.path), kb.kb_entry, {"section": key}, name=f"kb-{key}"),
    ]

urlpatterns = [
    path("", detail.index, name="index"),
    path(_("harita/yeni/"), create.personal, name="personal-create"),
    path(_("uyum/yeni/"), create.composite, name="composite-create"),
    path(_("aile-penta/yeni/"), create.penta, name="penta-create"),
    path(_("bilgi-bankasi/"), include(kb_patterns)),
]

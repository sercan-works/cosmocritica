from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views
from .rectify import views as rectify

app_name = "astrology"

urlpatterns = [
    path("", views.index, name="index"),
    path(_("dogum-haritasi/yeni/"), views.natal_create, name="natal-create"),
    path(_("transit/"), views.transit_create, name="transit-create"),
    path(_("sinastri/yeni/"), views.synastry_create, name="synastry-create"),
    path(_("yukselen-bul/"), rectify.start, name="rectify-start"),
    path(_("yukselen-bul/<uuid:public_id>/"), rectify.session, name="rectify"),
]

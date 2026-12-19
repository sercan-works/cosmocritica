from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "astrology"

urlpatterns = [
    path("", views.index, name="index"),
    path(_("dogum-haritasi/yeni/"), views.natal_create, name="natal-create"),
]

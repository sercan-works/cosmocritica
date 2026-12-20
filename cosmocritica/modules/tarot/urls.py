from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "tarot"

urlpatterns = [
    path("", views.index, name="index"),
    path(_("gunun-karti/"), views.daily_create, name="daily-create"),
    path(_("uc-kart/"), views.three_create, name="three-create"),
    path(_("kelt-haci/"), views.celtic_create, name="celtic-create"),
    path(_("iliski/"), views.relationship_create, name="relationship-create"),
    path(_("<uuid:public_id>/yorum/"), views.ai_summary, name="ai"),
    path(_("kartlar/"), views.card_list, name="cards"),
    path(_("kartlar/<slug:slug>/"), views.card_detail, name="card"),
]

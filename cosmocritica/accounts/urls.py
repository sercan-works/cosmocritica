from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.overview, name="panel"),
    path(_("haritalar/"), views.charts, name="charts"),
    path(_("kisiler/"), views.people, name="people"),
    path(_("kisiler/<uuid:public_id>/duzenle/"), views.person_edit, name="person-edit"),
    path(_("kisiler/<uuid:public_id>/sil/"), views.person_delete, name="person-delete"),
    path(_("ayarlar/"), views.account_settings, name="settings"),
    path(_("verilerim/"), views.my_data, name="data"),
    path(_("hesabi-sil/"), views.account_delete, name="delete"),
]

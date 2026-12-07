from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "charts"

urlpatterns = [
    path(_("yeni/"), views.new, name="new"),
    path("<uuid:public_id>/", views.detail, name="detail"),
    path(_("<uuid:public_id>/sil/"), views.delete, name="delete"),
    path(_("<uuid:public_id>/paylas/"), views.share, name="share"),
]

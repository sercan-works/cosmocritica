from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "assistant"

urlpatterns = [
    path("", views.index, name="index"),
    path(_("gonder/"), views.send, name="new"),
    path("<uuid:public_id>/", views.conversation, name="conversation"),
    path(_("<uuid:public_id>/gonder/"), views.send, name="send"),
    path(_("<uuid:public_id>/sil/"), views.delete, name="delete"),
]

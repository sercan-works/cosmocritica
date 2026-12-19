from django.urls import path

from . import views

app_name = "tarot"

urlpatterns = [
    path("", views.index, name="index"),
]

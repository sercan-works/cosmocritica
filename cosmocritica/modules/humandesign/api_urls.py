from django.urls import path

from .views import api

app_name = "hd-api"

urlpatterns = [
    path("transit/", api.transit, name="transit"),
]

from django.urls import path

from . import views

app_name = "geo"

urlpatterns = [
    path("cities/", views.city_search, name="city_search"),
]

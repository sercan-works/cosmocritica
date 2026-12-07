from django.urls import path

from . import views

app_name = "theming"

urlpatterns = [
    path("<slug:slug>.<int:version>.css", views.theme_css, name="css"),
    path("onizleme/<slug:slug>/", views.preview, name="preview"),
]

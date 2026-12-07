from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import Admin1, City, Country


@admin.register(Country)
class CountryAdmin(ModelAdmin):
    list_display = ("code", "name_tr", "name", "population")
    search_fields = ("code", "name", "name_tr")


@admin.register(Admin1)
class Admin1Admin(ModelAdmin):
    list_display = ("code", "name", "country")
    search_fields = ("code", "name", "ascii_name")
    list_filter = ("country",)


@admin.register(City)
class CityAdmin(ModelAdmin):
    list_display = ("display_name", "timezone", "population")
    search_fields = ("search_key", "name")
    list_filter = ("country",)
    readonly_fields = ("geonameid", "search_key", "search_terms", "gn_modified")
    show_full_result_count = False

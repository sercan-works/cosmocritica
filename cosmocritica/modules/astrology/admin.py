from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import PersonNatal


@admin.register(PersonNatal)
class PersonNatalAdmin(ModelAdmin):
    list_display = (
        "person",
        "sun_sign",
        "moon_sign",
        "asc_sign",
        "house_system_used",
        "time_certain",
        "computed_at",
    )
    list_filter = ("sun_sign", "moon_sign", "asc_sign", "time_known", "time_certain", "engine_version")
    search_fields = ("person__name",)
    list_select_related = ("person",)
    readonly_fields = [f.name for f in PersonNatal._meta.fields]
    date_hierarchy = "computed_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

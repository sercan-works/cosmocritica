from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import ModuleSetting


@admin.register(ModuleSetting)
class ModuleSettingAdmin(ModelAdmin):
    list_display = ("__str__", "slug", "enabled", "show_in_nav", "nav_order", "owns_hero")
    list_editable = ("enabled", "show_in_nav", "nav_order")
    readonly_fields = ("slug", "updated_at")

    def has_add_permission(self, request):
        return False  # rows are created for registered modules after `migrate`

    def has_delete_permission(self, request, obj=None):
        return False

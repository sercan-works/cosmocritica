from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import ConsentRecord, LegalDocument


@admin.register(LegalDocument)
class LegalDocumentAdmin(ModelAdmin):
    list_display = ("title", "kind", "version", "is_current", "is_draft", "published_at")
    list_filter = ("kind", "is_current", "is_draft")
    readonly_fields = ("created_at", "updated_at")
    fields = ("kind", "version", "title", "summary", "body_md", "is_current", "is_draft", "published_at")

    def has_delete_permission(self, request, obj=None):
        # Texts someone has consented to must stay available as evidence.
        if obj is not None and obj.consentrecord_set.exists():
            return False
        return super().has_delete_permission(request, obj)


@admin.register(ConsentRecord)
class ConsentRecordAdmin(ModelAdmin):
    list_display = ("created_at", "kind", "granted", "source", "user", "visitor_id", "person", "ip")
    list_filter = ("kind", "granted", "source")
    search_fields = ("user__email", "ip", "person__name")
    date_hierarchy = "created_at"
    show_full_result_count = False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

"""Admin pieces every module's KB shares (the kb app registers no models of its own)."""

from django.contrib import admin, messages
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .models import KBStatus


class KBStatusActions:
    """Bulk status changes. Publishing skips rows that have no text yet (only a title)."""

    actions = ("publish", "mark_review", "mark_draft")

    def _set_status(self, request, queryset, status: str) -> int:
        return queryset.exclude(status=status).update(status=status, updated_at=timezone.now())

    @admin.action(description=_("Seçilenleri yayımla"))
    def publish(self, request, queryset):
        ready = [obj.pk for obj in queryset if obj.has_text]
        done = self._set_status(request, queryset.filter(pk__in=ready), KBStatus.PUBLISHED)
        self.message_user(request, ngettext("%d kayıt yayımlandı.", "%d kayıt yayımlandı.", done) % done)
        if skipped := len(queryset) - len(ready):
            self.message_user(
                request,
                ngettext("Metni olmayan %d kayıt atlandı.", "Metni olmayan %d kayıt atlandı.", skipped)
                % skipped,
                messages.WARNING,
            )

    @admin.action(description=_("Seçilenleri incelemeye al"))
    def mark_review(self, request, queryset):
        done = self._set_status(request, queryset, KBStatus.REVIEW)
        self.message_user(request, ngettext("%d kayıt incelemede.", "%d kayıt incelemede.", done) % done)

    @admin.action(description=_("Seçilenleri taslağa çevir"))
    def mark_draft(self, request, queryset):
        done = self._set_status(request, queryset, KBStatus.DRAFT)
        self.message_user(
            request, ngettext("%d kayıt taslağa çevrildi.", "%d kayıt taslağa çevrildi.", done) % done
        )

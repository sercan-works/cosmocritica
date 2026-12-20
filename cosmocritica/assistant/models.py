"""Conversations with the private AI assistant.

``Message.content`` holds the content blocks exactly as they went to the API (user turns:
the typed message, or the tool results) or came back from it (assistant turns). A
conversation is only ever appended to: Claude's thinking blocks stay valid only while every
earlier message, the system prompt and the tool list are unchanged.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Depth(models.TextChoices):
    STANDARD = "standard", _("Standart")
    DEEP = "deep", _("Derin analiz")


class Conversation(models.Model):
    public_id = models.UUIDField(_("genel kimlik"), default=uuid.uuid4, unique=True, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("hesap"),
        on_delete=models.CASCADE,
        related_name="assistant_conversations",
    )
    title = models.CharField(_("başlık"), max_length=120, blank=True)
    model = models.CharField(_("model"), max_length=64)
    depth = models.CharField(_("derinlik"), max_length=10, choices=Depth.choices, default=Depth.STANDARD)
    input_tokens = models.PositiveBigIntegerField(_("girdi token"), default=0)
    output_tokens = models.PositiveBigIntegerField(_("çıktı token"), default=0)
    cache_write_tokens = models.PositiveBigIntegerField(_("önbelleğe yazılan token"), default=0)
    cache_read_tokens = models.PositiveBigIntegerField(_("önbellekten okunan token"), default=0)
    cost_usd = models.DecimalField(_("tahmini maliyet ($)"), max_digits=10, decimal_places=4, default=0)
    created_at = models.DateTimeField(_("oluşturulma"), default=timezone.now)
    updated_at = models.DateTimeField(_("son mesaj"), default=timezone.now)

    class Meta:
        verbose_name = _("sohbet")
        verbose_name_plural = _("sohbetler")
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["owner", "-updated_at"], name="assistant_conv_owner_idx")]
        permissions = [("use_assistant", _("AI asistanı kullanabilir"))]

    def __str__(self) -> str:
        return self.title or str(_("Yeni sohbet"))

    def get_absolute_url(self) -> str:
        return reverse("assistant:conversation", args=[self.public_id])


class Role(models.TextChoices):
    USER = "user", _("Kullanıcı")
    ASSISTANT = "assistant", _("Asistan")


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation, verbose_name=_("sohbet"), on_delete=models.CASCADE, related_name="messages"
    )
    seq = models.PositiveIntegerField(_("sıra"))
    role = models.CharField(_("rol"), max_length=10, choices=Role.choices)
    #: API content blocks, unchanged (see the module docstring).
    content = models.JSONField(_("içerik"), default=list)
    #: Assistant turns: the model that answered (a fallback may differ from the one asked).
    model = models.CharField(_("model"), max_length=64, blank=True)
    stop_reason = models.CharField(_("bitiş nedeni"), max_length=24, blank=True)
    usage = models.JSONField(_("token kullanımı"), null=True, blank=True)
    created_at = models.DateTimeField(_("zaman"), default=timezone.now)

    class Meta:
        verbose_name = _("mesaj")
        verbose_name_plural = _("mesajlar")
        ordering = ["conversation", "seq"]
        constraints = [models.UniqueConstraint(fields=["conversation", "seq"], name="assistant_message_seq")]

    def __str__(self) -> str:
        return f"{self.conversation_id}#{self.seq} {self.role}"

    @property
    def is_prompt(self) -> bool:
        """A message the person typed (the other user turns carry tool results)."""
        return self.role == Role.USER and not any(b.get("type") == "tool_result" for b in self.content)

    @property
    def prompt_text(self) -> str:
        """The typed text: the last text block (the first one is the date context)."""
        texts = [b["text"] for b in self.content if b.get("type") == "text"]
        return texts[-1] if texts else ""

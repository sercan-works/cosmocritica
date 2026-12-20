"""The assistant's pages: the conversation list, one conversation, sending a message, deleting.

Only the owner and accounts with the ``assistant.use_assistant`` permission get in: others get
a 404, signed-out visitors the sign-in page. Sending answers a ``fetch`` that accepts
``text/event-stream`` with server-sent events (``conversation`` for a new one, ``delta``,
``tool``, ``reset``, then ``done`` with the rendered answer or ``error``); a plain form POST
waits for the whole answer and redirects to the conversation.
"""

from __future__ import annotations

import json
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.http import Http404, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from . import chat, focus, presenters
from .models import Conversation, Depth

TEMPLATE = "assistant/chat.html"
SIDEBAR_SIZE = 50


def assistant_view(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not chat.can_use(request.user):
            raise Http404
        return view(request, *args, **kwargs)

    return wrapped


def _own(request, public_id) -> Conversation:
    return get_object_or_404(Conversation, public_id=public_id, owner=request.user)


def _context(request, conversation: Conversation | None, chart_focus: focus.Focus | None = None) -> dict:
    conf = settings.COSMO_ASSISTANT
    return {
        "conversation": conversation,
        "focus": chart_focus,
        "conversations": Conversation.objects.filter(owner=request.user)[:SIDEBAR_SIZE],
        "turns": presenters.turns(conversation) if conversation else [],
        "configured": chat.is_configured(),
        "cap_reached": chat.cap_reached(request.user),
        "daily_messages": conf["daily_messages"],
        "used_today": chat.used_today(request.user),
        "max_chars": conf["max_message_chars"],
        "depths": Depth.choices,
        "model_choices": chat.model_choices(),
        "default_model": conf["model"],
        "model_label": chat.model_label(conversation.model) if conversation else "",
        "send_url": reverse("assistant:send", args=[conversation.public_id])
        if conversation
        else reverse("assistant:new"),
    }


@assistant_view
@require_GET
def index(request):
    chart_focus = focus.for_chart(request.user, request.GET.get("harita", ""))
    return render(request, TEMPLATE, _context(request, None, chart_focus))


@assistant_view
@require_GET
def conversation(request, public_id):
    return render(request, TEMPLATE, _context(request, _own(request, public_id)))


def _refuse(request, message: str, status: int, streaming: bool, back: str):
    if streaming:
        return JsonResponse({"ok": False, "message": message}, status=status)
    messages.error(request, message)
    return redirect(back)


def _sse(conversation: Conversation, events, first: dict | None, language: str):
    def line(kind: str, data: dict) -> str:
        return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    try:
        with translation.override(language):
            if first:
                yield line("conversation", first)
            for event in events:
                data = event.data
                if event.kind == "done":
                    turn = presenters.last_turn(conversation)
                    data = {**data, "html": render_to_string("assistant/partials/turn.html", {"turn": turn})}
                yield line(event.kind, data)
    finally:
        # A browser that left: finish the turn anyway, so the stored history stays whole.
        for _event in events:
            pass
        chat.unlock(conversation)


@assistant_view
@require_POST
def send(request, public_id=None):
    streaming = "text/event-stream" in request.headers.get("Accept", "")
    back = reverse("assistant:conversation", args=[public_id]) if public_id else reverse("assistant:index")
    if not chat.is_configured():
        return _refuse(request, _("Asistan şu an kapalı."), 503, streaming, back)
    text = request.POST.get("message", "").strip()
    limit = settings.COSMO_ASSISTANT["max_message_chars"]
    if not text:
        return _refuse(request, _("Bir mesaj yazın."), 400, streaming, back)
    if len(text) > limit:
        message = _("Mesaj en çok %(limit)s karakter olabilir.") % {"limit": limit}
        return _refuse(request, message, 400, streaming, back)
    if chat.cap_reached(request.user):
        return _refuse(
            request, _("Bugünkü mesaj sınırına ulaştınız. Yarın devam edebilirsiniz."), 429, streaming, back
        )

    first = None
    note = ""
    if public_id is None:
        if chart_focus := focus.for_chart(request.user, request.POST.get("harita", "")):
            note = chart_focus.context()
        conversation = chat.start(request.user, request.POST.get("depth", ""), request.POST.get("model", ""))
        first = {
            "url": conversation.get_absolute_url(),
            "send_url": reverse("assistant:send", args=[conversation.public_id]),
        }
    else:
        conversation = _own(request, public_id)
    if not chat.lock(conversation):
        message = _("Bu sohbette bir yanıt hâlâ hazırlanıyor.")
        return _refuse(request, message, 409, streaming, conversation.get_absolute_url())

    chat.count_one(request.user)
    events = chat.run_turn(conversation, text, request.user, note)
    if streaming:
        response = StreamingHttpResponse(
            _sse(conversation, events, first, translation.get_language()),
            content_type="text/event-stream; charset=utf-8",
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"  # nginx: pass each event on at once
        return response
    # Without JavaScript: wait for the whole answer, then show the conversation.
    last = None
    try:
        for last in events:  # noqa: B007 - only the final event matters
            pass
    finally:
        chat.unlock(conversation)
    if last is None or last.kind == "error":
        messages.error(request, last.data.get("message") if last else str(chat.FAILED))
    return redirect(conversation.get_absolute_url())


@assistant_view
@require_POST
def delete(request, public_id):
    conversation = _own(request, public_id)
    if not chat.lock(conversation):
        messages.error(request, _("Yanıt hazırlanırken sohbet silinemez."))
        return redirect(conversation.get_absolute_url())
    try:
        conversation.delete()
    finally:
        chat.unlock(conversation)
    messages.success(request, _("Sohbet silindi."))
    return redirect("assistant:index")

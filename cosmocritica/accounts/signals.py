"""Account lifecycle → ownership claims + activity log."""

from allauth.account.signals import user_signed_up
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver
from django.utils import timezone

from cosmocritica.activity.events import log_event
from cosmocritica.activity.models import EventType
from cosmocritica.charts.services import claim_for_user, rotate_identity
from cosmocritica.legal.models import ConsentSource, DocumentKind
from cosmocritica.legal.services import record_consent

from .models import User


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    User.objects.filter(pk=user.pk).update(last_seen_at=timezone.now())
    if request is None:
        return
    result = claim_for_user(request, user)
    log_event(
        request,
        EventType.LOGIN,
        user=user,
        metadata={
            "claimed_people": result.people,
            "claimed_charts": result.charts,
            "new_identity": result.new_identity,
        },
    )


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if request is None:
        return
    log_event(request, EventType.LOGOUT, user=user)
    rotate_identity(request)


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    if request is None:
        return
    attempted = str(credentials.get("email") or credentials.get("username") or "")[:254]
    log_event(request, EventType.LOGIN_FAILED, meaningful=False, metadata={"email": attempted})


@receiver(user_signed_up)
def on_signup(sender, request, user, **kwargs):
    if request is None:
        return
    log_event(request, EventType.SIGNUP, user=user)
    # The sign-up page states that signing up accepts the terms; keep which version.
    record_consent(request, DocumentKind.TERMS, source=ConsentSource.SIGNUP, user=user)

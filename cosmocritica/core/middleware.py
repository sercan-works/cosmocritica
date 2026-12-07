"""Platform middleware."""

from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _


class AdminCSPReportOnlyMiddleware:
    """Downgrade CSP to report-only on the admin.

    django-unfold ships inline scripts/styles (Alpine.js). Enforcing our strict
    site-wide policy there would break it, so admin responses carry the same
    policy as *report-only* instead. Must be listed after
    ``ContentSecurityPolicyMiddleware`` so this runs first on the way out.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.prefix = "/" + settings.ADMIN_URL_PREFIX.lstrip("/")

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(self.prefix):
            response._csp_config = {}
            response._csp_ro_config = settings.SECURE_CSP
        return response


class StaffMFAMiddleware:
    """With ``COSMO_REQUIRE_STAFF_MFA``, staff must turn on two-factor sign-in before using the admin.

    The admin holds everyone's birth data. Its login page is routed through allauth
    (see ``config/urls.py``), so a staff member with an authenticator always passes
    the second step; this middleware makes sure every staff member has one.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.prefix = "/" + settings.ADMIN_URL_PREFIX.lstrip("/")

    def __call__(self, request):
        if (
            settings.COSMO_REQUIRE_STAFF_MFA
            and request.path.startswith(self.prefix)
            and request.user.is_authenticated
            and request.user.is_staff
        ):
            from allauth.account.models import EmailAddress
            from allauth.mfa.utils import is_mfa_enabled

            if not is_mfa_enabled(request.user):
                next_q = f"?next={quote(request.get_full_path())}"
                # allauth only lets a verified address add an authenticator. Opening the e-mail
                # page also creates the address record for users made with createsuperuser.
                if not EmailAddress.objects.filter(user=request.user, verified=True).exists():
                    messages.warning(
                        request,
                        _(
                            "Yönetim paneli iki adımlı doğrulama ister. Önce e-posta adresinizi "
                            "doğrulayın, ardından doğrulama uygulamanızı ekleyin."
                        ),
                    )
                    return redirect(reverse("account_email") + next_q)
                messages.warning(
                    request,
                    _("Yönetim paneline girmeden önce iki adımlı doğrulamayı açmanız gerekiyor."),
                )
                return redirect(reverse("mfa_activate_totp") + next_q)
        return self.get_response(request)

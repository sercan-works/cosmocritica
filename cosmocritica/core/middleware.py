"""Platform middleware."""

from django.conf import settings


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

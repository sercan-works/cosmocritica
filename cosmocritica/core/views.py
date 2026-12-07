from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


def home(request):
    from .modules import hero_descriptor

    context = {}
    descriptor = hero_descriptor()
    if descriptor is not None:
        context = {
            "hero_template": descriptor.hero_template,
            **(descriptor.hero(request) if descriptor.hero else {}),
        }
    return render(request, "core/home.html", context)


@never_cache
@require_GET
def health(request):
    """Liveness/readiness probe: verifies the database connection."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})

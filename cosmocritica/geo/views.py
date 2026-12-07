from django.http import JsonResponse
from django.views.decorators.http import require_GET

from cosmocritica.core.ratelimit import ratelimit_ip

from .search import search_cities


@require_GET
@ratelimit_ip("geo-search", "60/m", "1000/h")
def city_search(request):
    query = request.GET.get("q", "")[:80]
    results = [city.to_dict() for city in search_cities(query)]
    response = JsonResponse({"results": results})
    response["Cache-Control"] = "public, max-age=3600"
    return response

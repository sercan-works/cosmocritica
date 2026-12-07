"""City autocomplete.

Candidates come from three cheap, index-backed queries and are then ranked together:

* primary name starts with the query ("izm" → İzmir)
* an alternate name starts with it ("londra" → London, "atina" → Athens)
* fuzzy primary-name match for typos ("ankra" → Ankara), only for 4+ characters

Ranking: exact name/alternate matches first, then population (Turkish places weighted
up so local towns beat foreign homonyms). A weak substring pass fills any gaps.
"""

from django.contrib.postgres.search import TrigramSimilarity

from .models import City
from .normalize import tr_fold

HOME_COUNTRY = "TR"
HOME_WEIGHT = 20
POOL = 30


def _weight(city: City) -> int:
    return city.population * (HOME_WEIGHT if city.country_id == HOME_COUNTRY else 1)


def _score(city: City, folded: str) -> tuple[int, int]:
    """Lower sorts first: (match tier, -weight). A primary-name exact match counts 10×,
    so 'kadikoy' prefers Kadıköy over a town that merely used to be called that, while
    'atina' still prefers Athens (alternate name) over a tiny Italian Atina."""
    primary_exact = city.search_key == folded
    alternate_exact = f"| {folded} |" in city.search_terms
    if primary_exact or alternate_exact:
        return (0, -_weight(city) * (10 if primary_exact else 1))
    return (1, -_weight(city))


def search_cities(query: str, limit: int = 10) -> list[City]:
    folded = tr_fold(query)
    if len(folded) < 2:
        return []
    base = City.objects.select_related("country", "admin1").order_by("-population")

    pool: dict[int, City] = {c.pk: c for c in base.filter(search_key__startswith=folded)[:POOL]}
    if len(folded) >= 3:
        # Word-start match on alternates; search_terms is stored as "| a | b |".
        for c in base.filter(search_terms__contains=f"| {folded}")[:POOL]:
            pool.setdefault(c.pk, c)
    if len(folded) >= 4 and not any(c.search_key == folded for c in pool.values()):
        fuzzy = (
            City.objects.select_related("country", "admin1")
            .filter(search_key__trigram_similar=folded)  # `%` operator → GIN index
            .annotate(sim=TrigramSimilarity("search_key", folded))
            .filter(sim__gt=0.4)
            .order_by("-sim", "-population")[:10]
        )
        for c in fuzzy:
            pool.setdefault(c.pk, c)

    ranked = sorted(pool.values(), key=lambda c: _score(c, folded))[:limit]
    if len(ranked) < limit and len(folded) >= 4:
        seen = [c.pk for c in ranked]
        ranked += list(base.filter(search_terms__contains=folded).exclude(pk__in=seen)[: limit - len(ranked)])
    return ranked

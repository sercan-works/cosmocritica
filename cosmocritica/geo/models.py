from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.utils.translation import gettext_lazy as _


class Country(models.Model):
    code = models.CharField(_("kod"), max_length=2, primary_key=True)
    name = models.CharField(_("ad (İngilizce)"), max_length=120)
    name_tr = models.CharField(_("ad (Türkçe)"), max_length=120, blank=True)
    geonameid = models.PositiveIntegerField(null=True, blank=True)
    population = models.BigIntegerField(default=0)

    class Meta:
        verbose_name = _("ülke")
        verbose_name_plural = _("ülkeler")
        ordering = ["name_tr"]

    def __str__(self) -> str:
        return self.name_tr or self.name

    @property
    def display_name(self) -> str:
        return self.name_tr or self.name


class Admin1(models.Model):
    code = models.CharField(_("kod"), max_length=20, primary_key=True)  # e.g. "TR.34"
    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name="regions")
    name = models.CharField(_("ad"), max_length=200)
    ascii_name = models.CharField(max_length=200, blank=True)
    geonameid = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = _("bölge")
        verbose_name_plural = _("bölgeler")

    def __str__(self) -> str:
        return self.name


class City(models.Model):
    geonameid = models.PositiveIntegerField(primary_key=True)
    name = models.CharField(_("ad"), max_length=200)
    ascii_name = models.CharField(max_length=200, blank=True)
    display_name = models.CharField(_("görünen ad"), max_length=400)
    search_key = models.CharField(max_length=200)
    search_terms = models.TextField(blank=True)
    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name="cities")
    admin1 = models.ForeignKey(
        Admin1, on_delete=models.SET_NULL, null=True, blank=True, related_name="cities"
    )
    latitude = models.DecimalField(_("enlem"), max_digits=9, decimal_places=6)
    longitude = models.DecimalField(_("boylam"), max_digits=9, decimal_places=6)
    timezone = models.CharField(_("saat dilimi"), max_length=64)
    population = models.BigIntegerField(_("nüfus"), default=0)
    feature_code = models.CharField(max_length=10, blank=True)
    gn_modified = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = _("şehir")
        verbose_name_plural = _("şehirler")
        indexes = [
            models.Index(fields=["search_key"], name="geo_city_key_like", opclasses=["varchar_pattern_ops"]),
            GinIndex(fields=["search_key"], name="geo_city_key_trgm", opclasses=["gin_trgm_ops"]),
            GinIndex(fields=["search_terms"], name="geo_city_terms_trgm", opclasses=["gin_trgm_ops"]),
            models.Index(fields=["country", "-population"], name="geo_city_country_pop"),
        ]

    def __str__(self) -> str:
        return self.display_name

    def to_dict(self) -> dict:
        return {
            "id": self.geonameid,
            "name": self.name,
            "label": self.display_name,
            "country": self.country_id,
            "lat": float(self.latitude),
            "lon": float(self.longitude),
            "tz": self.timezone,
        }

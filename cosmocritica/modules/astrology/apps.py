from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class AstrologyConfig(AppConfig):
    name = "cosmocritica.modules.astrology"
    label = "astrology"
    verbose_name = _("Astroloji")

    def ready(self) -> None:
        from cosmocritica.core.registry import ChartKind, ModuleDescriptor, registry

        from .kb_structure import on_post_migrate

        post_migrate.connect(on_post_migrate, sender=self, dispatch_uid="astrology-kb-structure")

        prefix = "cosmocritica.modules.astrology"
        registry.register(
            ModuleDescriptor(
                slug="astrology",
                name=_("Astroloji"),
                description=_(
                    "Doğum haritası yorumu: gezegenleriniz hangi burçta ve evde, kişiliğinize ne anlatıyor."
                ),
                index_url_name="astrology:index",
                order=20,
                chart_detail_view=f"{prefix}.views.chart_detail",
                chart_refresh=f"{prefix}.services.refresh_chart",
                person_export=f"{prefix}.services.export_person",
                person_refresh=f"{prefix}.services.refresh_person",
                person_summary=f"{prefix}.services.person_summaries",
                admin_dashboard=f"{prefix}.admin_hooks.dashboard_panels",
                person_preview=f"{prefix}.admin_hooks.person_preview",
                chart_kinds=(
                    ChartKind(
                        "natal",
                        _("Doğum haritası"),
                        _("Doğduğunuz andaki gökyüzü: Güneş, Ay ve yükselen burcunuz, evler ve açılar."),
                        "astrology:natal-create",
                        order=1,
                    ),
                    ChartKind(
                        "transit",
                        _("Transitler"),
                        _(
                            "Bugünün (ya da seçtiğiniz günün) gökyüzü doğum haritanıza nasıl dokunuyor; "
                            "önümüzdeki 12 ayın önemli geçişleri."
                        ),
                        "astrology:transit-create",
                        order=2,
                    ),
                    ChartKind(
                        "synastry",
                        _("Sinastri"),
                        _(
                            "İki kişinin haritası karşılıklı: aralarındaki açılar ve birbirinin evlerine düşen gezegenler."
                        ),
                        "astrology:synastry-create",
                        min_people=2,
                        max_people=2,
                        order=3,
                    ),
                ),
            )
        )

from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class HumanDesignConfig(AppConfig):
    name = "cosmocritica.modules.humandesign"
    label = "humandesign"
    verbose_name = "Human Design"

    def ready(self) -> None:
        from cosmocritica.core.registry import ChartKind, ModuleDescriptor, registry

        from .kb_structure import on_post_migrate

        post_migrate.connect(on_post_migrate, sender=self, dispatch_uid="humandesign-kb-structure")
        prefix = "cosmocritica.modules.humandesign"
        registry.register(
            ModuleDescriptor(
                slug="humandesign",
                name="Human Design",
                description=_("Bodygraph, tip, strateji, otorite, profil ve ilişki haritaları."),
                index_url_name="humandesign:index",
                icon="humandesign",
                order=10,
                chart_detail_view=f"{prefix}.views.detail.chart_detail",
                chart_refresh=f"{prefix}.services.refresh_chart",
                person_export=f"{prefix}.services.export_person",
                person_refresh=f"{prefix}.services.refresh_person",
                person_summary=f"{prefix}.services.person_summaries",
                hero_template="humandesign/hero.html",
                hero_context=f"{prefix}.views.hero.hero_context",
                sitemaps=f"{prefix}.sitemaps.sitemaps",
                admin_dashboard=f"{prefix}.admin_hooks.dashboard_panels",
                person_preview=f"{prefix}.admin_hooks.person_preview",
                chart_kinds=(
                    ChartKind(
                        "personal",
                        _("Kişisel harita"),
                        _("Tek kişinin bodygraph'ı: tip, strateji, otorite, profil, haç ve değişkenler."),
                        "humandesign:personal-create",
                        icon="personal",
                        order=1,
                    ),
                    ChartKind(
                        "composite",
                        _("Aşk uyumu"),
                        _(
                            "İki kişinin haritası üst üste: elektromanyetik çekim, arkadaşlık, baskınlık, uzlaşma."
                        ),
                        "humandesign:composite-create",
                        min_people=2,
                        max_people=2,
                        icon="composite",
                        order=2,
                    ),
                    ChartKind(
                        "penta",
                        _("Aile pentası"),
                        _(
                            "3–5 kişilik ailenin ortak alanı: penta kanalları, boşluklar ve kimin neyi taşıdığı."
                        ),
                        "humandesign:penta-create",
                        min_people=3,
                        max_people=5,
                        icon="penta",
                        order=3,
                    ),
                ),
            )
        )

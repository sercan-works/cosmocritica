from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class TarotConfig(AppConfig):
    name = "cosmocritica.modules.tarot"
    label = "tarot"
    verbose_name = _("Tarot")

    def ready(self) -> None:
        from cosmocritica.core.registry import ChartKind, ModuleDescriptor, registry

        from .kb_structure import on_post_migrate

        post_migrate.connect(on_post_migrate, sender=self, dispatch_uid="tarot-kb-structure")

        prefix = "cosmocritica.modules.tarot"
        # A reading has no people: every kind takes zero (see charts.services.save_chart).
        no_people = {"min_people": 0, "max_people": 0}
        registry.register(
            ModuleDescriptor(
                slug="tarot",
                name=_("Tarot"),
                description=_(
                    "Kartlarınızı kendiniz seçin: günün kartı, üç kart, Kelt Haçı ve ilişki açılımı; "
                    "aşk, kariyer ya da genel bir soru için."
                ),
                index_url_name="tarot:index",
                icon="tarot",
                order=30,
                chart_detail_view=f"{prefix}.views.chart_detail",
                sitemaps=f"{prefix}.sitemaps.sitemaps",
                admin_dashboard=f"{prefix}.admin_hooks.dashboard_panels",
                # The home page shows this band (core/home.html renders every module's promo).
                extra={"home_promo": "tarot/partials/home_promo.html"},
                chart_kinds=(
                    ChartKind(
                        "daily",
                        _("Günün kartı"),
                        _("Güne tek bir kartla başlayın; aynı gün içinde kartınız değişmez."),
                        "tarot:daily-create",
                        icon="tarot-daily",
                        order=1,
                        **no_people,
                    ),
                    ChartKind(
                        "three",
                        _("Üç kart"),
                        _("Geçmiş, şimdi ve gelecek: bir konunun nereden gelip nereye gittiği."),
                        "tarot:three-create",
                        icon="three",
                        order=2,
                        **no_people,
                    ),
                    ChartKind(
                        "celtic",
                        _("Kelt Haçı"),
                        _("On kartlık klasik açılım: durumu, engeli, kökleri ve olası sonucu derinlemesine."),
                        "tarot:celtic-create",
                        icon="celtic",
                        order=3,
                        **no_people,
                    ),
                    ChartKind(
                        "relationship",
                        _("İlişki açılımı"),
                        _("Siz, o ve aranızdaki bağ: beş kartla bir ilişkinin zorluğu ve potansiyeli."),
                        "tarot:relationship-create",
                        icon="relationship",
                        order=4,
                        **no_people,
                    ),
                ),
            )
        )

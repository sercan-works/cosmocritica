"""Astrology in the owner's admin: stored natal charts and rising-sign finder sessions
(read-only), and the reading texts.

Reading-text rows are created by the structure sync; editors only write texts, so add
and delete are disabled. Plain ``TranslationAdmin``, as in the Human Design KB (the
tabbed variant pulls jQuery UI from a CDN).
"""

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.shortcuts import redirect
from django.urls import path, reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView
from modeltranslation.admin import TranslationAdmin
from unfold.admin import ModelAdmin
from unfold.decorators import action
from unfold.views import UnfoldModelAdminViewMixin
from unfold.widgets import UnfoldAdminCheckboxSelectMultipleWidget, UnfoldAdminDecimalFieldWidget

from cosmocritica.kb.admin import KBStatusActions

from . import kb_keys as K
from .engine import rectification as R
from .models import NODE_LIST_FIELDS, AstroText, PersonNatal, Rectification, RectificationTuning
from .rectify import calibration
from .rectify import texts as RT

NAMES_HELP = _(
    "İsimler yer tutucuyla yazılır: açı metinlerinde {a} çiftteki ilk noktanın sahibi, {b} ikincinin; "
    "ev metinlerinde {a} gezegenin sahibi, {b} evin sahibi. Ekler ünlü "
    "uyumuna göre eklenir: {a:nin} → Ayşe’nin / Mehmet’in, {a:i} → Ayşe’yi, {a:e} → Ayşe’ye, "
    "{a:de} → Ayşe’de, {a:den} → Ayşe’den, {a:le} → Ayşe’yle."
)


@admin.register(PersonNatal)
class PersonNatalAdmin(ModelAdmin):
    list_display = (
        "person",
        "sun_sign",
        "moon_sign",
        "asc_sign",
        "house_system_used",
        "time_certain",
        "computed_at",
    )
    list_filter = ("sun_sign", "moon_sign", "asc_sign", "time_known", "time_certain", "engine_version")
    search_fields = ("person__name",)
    list_select_related = ("person",)
    readonly_fields = [f.name for f in PersonNatal._meta.fields]
    date_hierarchy = "computed_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class RectifyReportView(UnfoldModelAdminViewMixin, TemplateView):
    """The calibration report: accuracy, reliability, what each question and source is worth."""

    title = _("Yükselen bulucu · kalibrasyon raporu")
    permission_required = ("astrology.view_rectification",)
    template_name = "astrology/admin/rectify_report.html"

    def get_context_data(self, **kwargs):
        version = self.request.GET.get("surum", "")
        return {**super().get_context_data(**kwargs), "report": calibration.report(version)}


@admin.register(Rectification)
class RectificationAdmin(ModelAdmin):
    """Finder sessions; the trial ones (``calibration``) show how often the guess was right."""

    actions_list = ["open_report"]

    def get_urls(self):
        view = self.admin_site.admin_view(RectifyReportView.as_view(model_admin=self))
        return [path("rapor/", view, name="astrology_rectification_report"), *super().get_urls()]

    @action(description=_("Kalibrasyon raporu"), url_path="rapor-ac", icon="monitoring")
    def open_report(self, request):
        return redirect(reverse("admin:astrology_rectification_report"))

    list_display = (
        "person",
        "status",
        "calibration",
        "predicted_sign",
        "true_sign",
        "true_rank",
        "stop_reason",
        "applied_at",
        "created_at",
    )
    list_filter = ("status", "calibration", "stop_reason", "true_rank", "engine_version")
    search_fields = ("person__name",)
    list_select_related = ("person",)
    readonly_fields = [f.name for f in Rectification._meta.fields]
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


def _weight_field(kind: str) -> forms.FloatField:
    return forms.FloatField(
        label=calibration.KIND_LABELS[kind],
        min_value=0.0,
        max_value=R.tuning.MAX_WEIGHT,
        initial=1.0,
        widget=UnfoldAdminDecimalFieldWidget(attrs={"step": "0.05"}),
        help_text=_("0 = hiç sayma, 1 = olduğu gibi, 3'e kadar = daha çok güven."),
    )


class TuningForm(forms.ModelForm):
    """The weights as four numbers and the switched-off questions as checkboxes."""

    w_anchor = _weight_field("anchor")
    w_family = _weight_field("family")
    w_event = _weight_field("event")
    w_question = _weight_field("question")
    disabled = forms.MultipleChoiceField(
        label=_("Sorulmayacak sorular"),
        required=False,
        widget=UnfoldAdminCheckboxSelectMultipleWidget,
        help_text=_(
            "Kapatılan soru yeni oturumlarda sorulmaz; daha önce verilmiş cevaplar sayılmaya devam eder."
        ),
    )

    class Meta:
        model = RectificationTuning
        fields = ("name", "note")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        weights = R.tuning.clean_weights(self.instance.weights)
        for kind in R.tuning.KINDS:
            self.fields[f"w_{kind}"].initial = weights[kind]
        self.fields["disabled"].choices = [(q.key, RT.QUESTIONS[q.key]["title"]) for q in R.BANK]
        self.fields["disabled"].initial = list(self.instance.disabled_questions or [])

    def save(self, commit=True):
        tuning = super().save(commit=False)
        tuning.weights = {kind: self.cleaned_data[f"w_{kind}"] for kind in R.tuning.KINDS}
        tuning.disabled_questions = sorted(self.cleaned_data["disabled"])
        if commit:
            tuning.save()
        return tuning


@admin.register(RectificationTuning)
class RectificationTuningAdmin(ModelAdmin):
    """Weights and switched-off questions; ``rectify_calibrate`` adds fitted ones, inactive."""

    form = TuningForm
    list_display = ("name", "source", "is_active", "sessions", "held_out_gain", "created_at", "activated_at")
    list_filter = ("source", "is_active")
    readonly_fields = (
        "source",
        "is_active",
        "sessions",
        "engine_version",
        "score_summary",
        "created_at",
        "activated_at",
    )
    actions = ["activate_selected", "deactivate_selected"]
    actions_detail = ["activate_detail"]

    def get_fieldsets(self, request, obj=None):
        weights = tuple(f"w_{kind}" for kind in R.tuning.KINDS)
        return [
            (None, {"fields": ("name", "note")}),
            (_("Ağırlıklar"), {"fields": weights}),
            (_("Sorular"), {"fields": ("disabled",)}),
            (
                _("Kayıt"),
                {
                    "fields": (
                        "source",
                        "is_active",
                        "sessions",
                        "engine_version",
                        "score_summary",
                        "created_at",
                        "activated_at",
                    )
                },
            ),
        ]

    @admin.display(description=_("Skorlar"))
    def score_summary(self, obj):
        """The fit in words: mean log₂ share of the true sign, higher is better."""
        scores = obj.scores or {}
        if not scores:
            return "—"

        def bits(value):
            return "—" if value is None else f"{value:.2f}".replace(".", ",")

        parts = [
            _(
                "Doğru burcun ortalama log₂ payı (yüksek daha iyi): başlangıç payları %(prior)s, "
                "eski ağırlıklar %(start)s, bu ağırlıklar %(fitted)s."
            )
            % {
                "prior": bits(scores.get("prior")),
                "start": bits(scores.get("start")),
                "fitted": bits(scores.get("fitted")),
            }
        ]
        if scores.get("cv_gain") is not None:
            gain = f"{scores['cv_gain']:+.3f}".replace(".", ",")
            parts.append(
                _("Ayrılan veride kazanç: %(gain)s bit (%(folds)s katlı).")
                % {"gain": gain, "folds": scores.get("folds")}
            )
        if not scores.get("enough"):
            parts.append(_("Önerilmez: az veri ya da ayrılan veride kazanç yok."))
        return " ".join(str(p) for p in parts)

    @admin.display(description=_("Ayrılan veride kazanç (bit)"))
    def held_out_gain(self, obj):
        gain = (obj.scores or {}).get("cv_gain")
        return "—" if gain is None else f"{gain:+.3f}"

    @transaction.atomic
    def _activate(self, request, tuning: RectificationTuning) -> None:
        RectificationTuning.objects.filter(is_active=True).exclude(pk=tuning.pk).update(is_active=False)
        tuning.is_active = True
        tuning.activated_at = timezone.now()
        tuning.save(update_fields=["is_active", "activated_at"])
        messages.success(
            request, _("“%(name)s” etkin: yeni adımlar bu ayarla hesaplanır.") % {"name": tuning}
        )
        scores = tuning.scores or {}
        if tuning.source == "calibration" and not scores.get("enough"):
            messages.warning(
                request,
                _("Bu ayar az veriyle ya da ayrılan veride kazanç göstermeden üretildi; dikkatli kullanın."),
            )

    @admin.action(description=_("Seçili ayarı etkinleştir"))
    def activate_selected(self, request, queryset):
        if queryset.count() != 1:
            messages.error(request, _("Etkinleştirmek için tek bir ayar seçin."))
            return
        self._activate(request, queryset.get())

    @admin.action(description=_("Etkinliği kaldır (varsayılana dön)"))
    def deactivate_selected(self, request, queryset):
        for tuning in queryset.filter(is_active=True):
            tuning.is_active = False
            tuning.save(update_fields=["is_active"])  # the signal clears the cached tuning
        messages.success(request, _("Etkin ayar kalmadıysa bütün ağırlıklar 1 ve bütün sorular açık."))

    @action(description=_("Etkinleştir"), url_path="etkinlestir")
    def activate_detail(self, request, object_id):
        self._activate(request, RectificationTuning.objects.get(pk=object_id))
        return redirect(reverse("admin:astrology_rectificationtuning_change", args=[object_id]))


@admin.register(AstroText)
class AstroTextAdmin(KBStatusActions, ModelAdmin, TranslationAdmin):
    list_display = ("title", "keynote", "status", "has_text_flag", "updated_at")
    list_filter = ("status", "kind", "body", "other", "tone", "sign", "house")
    search_fields = ("title", "key", "keynote", "summary")
    readonly_fields = ("key", "kind", "body", "other", "tone", "sign", "house")
    fields = ("key", "title", "keynote", "summary", "body_md", "status")
    list_per_page = 100

    def get_fields(self, request, obj=None):
        fields = super().get_fields(request, obj)
        if obj is not None and K.has_lists(obj.key):
            # Node axes and the money texts also list what to lean into and what to loosen.
            return (*fields[:-1], *NODE_LIST_FIELDS, fields[-1])
        return fields

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        if obj is not None and K.has_names(obj.key):
            # Synastry pair texts name the two people through placeholders.
            for name, field in form.base_fields.items():
                if name.startswith(("keynote", "summary")):
                    field.help_text = NAMES_HELP
        return form

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(boolean=True, description=_("metin var"))
    def has_text_flag(self, obj):
        return obj.has_text

"""Module registry: how Human Design, astrology, dream school… plug into the platform.

Each module registers one :class:`ModuleDescriptor` from its ``AppConfig.ready()``.
Navigation, the "new chart" chooser, the user panel and the generic chart URLs
(``/harita/<uuid>/``) are all driven from here, so adding a module never touches
platform code. Callables are referenced by dotted path and imported lazily to
keep ``ready()`` free of import cycles.

Runtime switches (enabled, nav order…) live in :class:`core.ModuleSetting` and
are editable from the admin; this registry holds what the code provides.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import cached_property

from django.urls import NoReverseMatch, reverse
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class ChartKind:
    """One kind of chart a module can create (personal, composite, family penta…)."""

    key: str
    title: str
    description: str
    create_url_name: str
    min_people: int = 1
    max_people: int = 1
    icon: str = ""
    order: int = 0
    module: str = ""  # filled in by the registry

    @property
    def id(self) -> str:
        return f"{self.module}.{self.key}"

    def create_url(self) -> str | None:
        try:
            return reverse(self.create_url_name)
        except NoReverseMatch:
            return None


@dataclass(frozen=True)
class ModuleTool:
    """A page a module offers next to its chart kinds that creates no chart itself
    (e.g. finding a rising sign from memories). Shown after the kinds, with its own call to action."""

    key: str
    title: str
    description: str
    url_name: str
    cta: str
    icon: str = ""

    def url(self) -> str | None:
        try:
            return reverse(self.url_name)
        except NoReverseMatch:
            return None


@dataclass(frozen=True)
class ModuleDescriptor:
    slug: str
    name: str
    description: str
    index_url_name: str
    chart_kinds: tuple[ChartKind, ...] = ()
    tools: tuple[ModuleTool, ...] = ()
    icon: str = ""
    order: int = 100
    # Dotted path to ``view(request, chart) -> HttpResponse`` for this module's charts.
    chart_detail_view: str = ""
    # Dotted path to ``refresh(chart) -> bool``: recompute stale results, True if anything changed.
    chart_refresh: str = ""
    # Dotted path to ``export(person) -> dict``: module data included in the user's data export.
    person_export: str = ""
    # Dotted path to ``refresh(person, reason) -> bool``: recompute this module's results for a
    # person whose birth data was edited; True if anything changed.
    person_refresh: str = ""
    # Dotted path to ``summaries(people) -> {person_pk: str}``: a one-line, module-specific
    # description of each person for lists (e.g. "Jeneratör · 2/4"). One call per page.
    person_summary: str = ""
    # Home-page hero this module can provide: a template to include and a dotted path to
    # ``context(request) -> dict``. The owner picks which module owns the hero (ModuleSetting).
    hero_template: str = ""
    hero_context: str = ""
    # Dotted path to ``sitemaps() -> {name: Sitemap}``: the module's public pages for /sitemap.xml.
    sitemaps: str = ""
    # Dotted path to ``panels() -> [{"title", "items": [{"label", "value", "percent"}]}]``:
    # distributions for the owner's admin dashboard (a query or two each; cached there).
    admin_dashboard: str = ""
    # Dotted path to ``preview(person) -> safe HTML``: this module's view of a person on the
    # admin's person page (e.g. a mini bodygraph). Empty string if there is nothing to show.
    person_preview: str = ""
    # Free-form hooks. ``home_promo``: a template the home page includes as a promo band.
    extra: dict = field(default_factory=dict)

    def index_url(self) -> str | None:
        try:
            return reverse(self.index_url_name)
        except NoReverseMatch:
            return None

    def kind(self, key: str) -> ChartKind | None:
        return next((k for k in self.chart_kinds if k.key == key), None)

    def _resolve(self, dotted: str) -> Callable | None:
        return import_string(dotted) if dotted else None

    @cached_property
    def detail_view(self) -> Callable | None:
        return self._resolve(self.chart_detail_view)

    @cached_property
    def refresh(self) -> Callable | None:
        return self._resolve(self.chart_refresh)

    @cached_property
    def exporter(self) -> Callable | None:
        return self._resolve(self.person_export)

    @cached_property
    def person_refresher(self) -> Callable | None:
        return self._resolve(self.person_refresh)

    @cached_property
    def person_summarizer(self) -> Callable | None:
        return self._resolve(self.person_summary)

    @cached_property
    def hero(self) -> Callable | None:
        return self._resolve(self.hero_context)

    @cached_property
    def sitemap_factory(self) -> Callable | None:
        return self._resolve(self.sitemaps)

    @cached_property
    def dashboard_panels(self) -> Callable | None:
        return self._resolve(self.admin_dashboard)

    @cached_property
    def person_previewer(self) -> Callable | None:
        return self._resolve(self.person_preview)


class RegistryError(Exception):
    pass


class Registry:
    def __init__(self) -> None:
        self._modules: dict[str, ModuleDescriptor] = {}

    def register(self, descriptor: ModuleDescriptor) -> ModuleDescriptor:
        if descriptor.slug in self._modules:
            raise RegistryError(f"Module {descriptor.slug!r} is already registered")
        keys = [k.key for k in descriptor.chart_kinds]
        if len(keys) != len(set(keys)):
            raise RegistryError(f"Module {descriptor.slug!r} has duplicate chart kinds")
        kinds = tuple(replace(k, module=descriptor.slug) for k in descriptor.chart_kinds)
        stored = replace(descriptor, chart_kinds=kinds)
        self._modules[descriptor.slug] = stored
        return stored

    def unregister(self, slug: str) -> None:
        """For tests."""
        self._modules.pop(slug, None)

    def get(self, slug: str) -> ModuleDescriptor | None:
        return self._modules.get(slug)

    def kind(self, module: str, key: str) -> ChartKind | None:
        descriptor = self.get(module)
        return descriptor.kind(key) if descriptor else None

    def all(self) -> list[ModuleDescriptor]:
        return sorted(self._modules.values(), key=lambda m: (m.order, m.slug))

    def enabled(self) -> list[ModuleDescriptor]:
        """Registered modules switched on in the admin, in navigation order."""
        from .modules import module_settings

        settings_map = module_settings()
        mods = [m for m in self._modules.values() if settings_map.get(m.slug, {}).get("enabled", True)]
        return sorted(mods, key=lambda m: (settings_map.get(m.slug, {}).get("nav_order", m.order), m.slug))

    def __contains__(self, slug: str) -> bool:
        return slug in self._modules


registry = Registry()

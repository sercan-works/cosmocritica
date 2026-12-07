import pytest
from django.http import Http404, HttpResponse

from cosmocritica.core.models import ModuleSetting
from cosmocritica.core.modules import hero_module, module_enabled, nav_modules, sync_module_settings
from cosmocritica.core.registry import ChartKind, ModuleDescriptor, Registry, RegistryError, registry
from cosmocritica.core.testing import FAKE_MODULE, make_request

pytestmark = pytest.mark.django_db


def test_register_fills_module_on_kinds():
    reg = Registry()
    stored = reg.register(FAKE_MODULE)
    assert {k.id for k in stored.chart_kinds} == {"testmod.single", "testmod.group"}
    assert reg.kind("testmod", "group").max_people == 5
    assert reg.kind("testmod", "nope") is None
    assert reg.kind("nomodule", "single") is None


def test_duplicate_module_or_kind_is_rejected():
    reg = Registry()
    reg.register(FAKE_MODULE)
    with pytest.raises(RegistryError):
        reg.register(FAKE_MODULE)
    twin = ChartKind("x", "X", "", "core:home")
    with pytest.raises(RegistryError):
        Registry().register(ModuleDescriptor("m", "M", "", "core:home", chart_kinds=(twin, twin)))


def test_lazy_callables_resolve(fake_module):
    assert fake_module.detail_view is not None
    assert fake_module.refresh is None
    assert fake_module.kind("single").create_url() == "/"


def test_settings_switch_modules_off_and_reorder(fake_module):
    assert "testmod" in [m.slug for m in registry.enabled()]
    ModuleSetting.objects.create(slug="testmod", enabled=False)
    assert "testmod" not in [m.slug for m in registry.enabled()]
    ModuleSetting.objects.filter(slug="testmod").update(enabled=True, show_in_nav=False)
    from django.core.cache import cache

    from cosmocritica.core.modules import CACHE_KEY

    cache.delete(CACHE_KEY)  # .update() bypasses signals
    assert "testmod" in [m.slug for m in registry.enabled()]
    assert "testmod" not in [m.slug for m in nav_modules()]


def test_sync_creates_rows_once(fake_module):
    ModuleSetting.objects.all().delete()
    assert sync_module_settings() >= 1
    assert ModuleSetting.objects.filter(slug="testmod", nav_order=FAKE_MODULE.order).exists()
    assert sync_module_settings() == 0


def test_hero_module_single(fake_module):
    assert hero_module() is None
    ModuleSetting.objects.create(slug="testmod", owns_hero=True)
    assert hero_module() == "testmod"


def test_module_enabled_decorator(fake_module):
    @module_enabled("testmod")
    def view(request):
        return HttpResponse("ok")

    assert view(make_request()).status_code == 200
    ModuleSetting.objects.create(slug="testmod", enabled=False)
    with pytest.raises(Http404):
        view(make_request())


def test_new_chart_chooser_lists_enabled_kinds(client, fake_module):
    response = client.get("/harita/yeni/")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Test modülü" in content
    assert "Tek kişi" in content
    assert "Grup" in content

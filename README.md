# Cosmo Critica

Modüler ezoterik platform. İlk modül **Human Design**; Batı astrolojisi, Vedik astroloji ve Rüya Okulu sonra eklenecek.

## Hızlı başlangıç

```bash
make install        # venv + pinned Python deps + npm deps
cp .env.example .env
make services       # Postgres 17 (55432), Valkey (56379), Mailpit (58025)
make migrate
make seed           # ephemeris (de440s), temalar, yasal metinler, bilgi bankası
.venv/bin/python manage.py import_geonames   # şehir veritabanı (GeoNames, CC-BY 4.0)
.venv/bin/python manage.py createsuperuser
npm run dev &       # Tailwind + esbuild watcher
make dev            # http://localhost:8000  ·  admin: /yonetim/
```

## Mimari

- `cosmocritica/astro/` — saf Python efemeris katmanı (Skyfield + NASA JPL de440s). Django import etmez.
- `cosmocritica/modules/humandesign/engine/` — saf Human Design hesap motoru.
- `cosmocritica/core` — modül registry, erişim politikası (kota kancası), oran sınırı.
- `cosmocritica/charts` — modülden bağımsız Kişi / Harita modelleri.
- `cosmocritica/activity` — ziyaretçi ve aktivite kaydı (sahip paneli).
- `cosmocritica/theming` — admin'den seçilen tema (CSS değişkenleri).
- `cosmocritica/geo` — GeoNames şehir arama ve saat dilimi.
- `cosmocritica/legal` — KVKK metinleri ve onay kayıtları.

Lisans notları için `THIRD_PARTY_NOTICES.md` dosyasına bakın.

## Bilgi bankası metinleri

Human Design bilgi bankasının yapısı (kapının merkezi, kanalın kapıları, haçlar…) motor verisinden gelir. Metinler `cosmocritica/modules/humandesign/kb_data/*.yaml` dosyalarındadır. Her dosya bir bölümdür ve kayıtları anahtarla adlandırır.

```bash
.venv/bin/python manage.py validate_kb_data            # YAML denetimi + kapsam tablosu (--strict: eksik metin de hata)
.venv/bin/python manage.py seed_hd_kb                  # yapı + metin; ikinci çalıştırmada "değişiklik yok"
.venv/bin/python manage.py seed_hd_kb --force          # admin'de değiştirilmiş metinlerin de üzerine yaz
```

- Seed bir kaydın metnini yazınca özetini (`source_hash`) saklar. Bir editör metni admin'de değiştirirse sonraki seed o kaydı atlar ve listeler.
- Durum (taslak / incelemede / yayında) bir kayda yalnızca ilk metniyle birlikte verilir; sonra editörlerindir. Admin listelerinde toplu "yayımla / incelemeye al / taslağa çevir" eylemleri var. Metni olmayan kayıt yayımlanmaz.
- Yalnızca **yayındaki** maddeler `sitemap.xml`'e girer. Taslak ve incelemedeki sayfalar `noindex` döner; incelemedekilerde "uzman incelemesinden geçiyor" notu görünür.
- Arama: `/human-design/bilgi-bankasi/ara/?q=` (Türkçe harf ve büyük/küçük harf duyarsız, önek eşleşmeli). Sayılar doğrudan maddeye gider: `34`, `20-57`, `34.5`, `4/1`.

## Yeni modül eklemek

Her modül `cosmocritica/modules/<ad>/` altında bir Django uygulamasıdır ve kendini `AppConfig.ready()` içinde kayıt defterine (registry) bildirir:

```python
from cosmocritica.core.registry import ChartKind, ModuleDescriptor, registry

registry.register(
    ModuleDescriptor(
        slug="astrology",
        name="Astroloji",
        description="…",
        index_url_name="astrology:index",
        chart_detail_view="cosmocritica.modules.astrology.views.chart_detail",  # /harita/<uuid>/ buraya düşer
        chart_refresh="cosmocritica.modules.astrology.services.refresh",  # motor sürümü değişince yeniden hesap
        sitemaps="cosmocritica.modules.astrology.sitemaps.sitemaps",  # /sitemap.xml'e katkı (isteğe bağlı)
        chart_kinds=(ChartKind("natal", "Doğum haritası", "…", "astrology:create-natal"),),
    )
)
```

Menü, "Yeni harita" seçici ve panel bu kayıttan beslenir. Modül yönetim panelindeki **Modül ayarları** ekranından açılıp kapatılabilir. Harita oluşturan servisler `charts.services.begin_chart → upsert_person → save_chart` sırasını izler. Erişim politikası (engelleme, hız sınırı, ileride kota) `begin_chart` içinde uygulanır.

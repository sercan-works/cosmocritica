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

## Yönetim paneli

`/yonetim/` (Unfold). Personel hesapları için iki adımlı doğrulama zorunludur (`COSMO_REQUIRE_STAFF_MFA`).

- **Genel bakış:** bugünkü ve son 7 günlük harita, kişi, ziyaretçi ve üye sayıları; 14 günlük harita grafiği; harita türleri; son kişiler (modül özetiyle); son hareketler; en çok girilen doğum yerleri; modüllerin dağılım panelleri (HD tip ve otorite); bilgi bankasında en çok arananlar. Beş dakikada bir yenilenir ve en fazla 15 sorgu kullanır.
- **Kişi sayfası:** mini bodygraph ve özellikler (modülün `person_preview` kancası), kişiyi giren ziyaretçinin ya da üyenin son hareketleri.
- **Ziyaretçi sayfası:** bütün yolculuk (sayfa görüntülemeleri dahil), girdiği kişiler, engelleme ve not.

## Saklama süreleri

Varsayılanlar KVKK aydınlatma metni taslağıyla aynıdır (hukukçu onayı bekliyor). Değerler `.env` içinden değiştirilebilir. Her gün çalıştırın: `make prune` (sıra önemlidir).

| Komut | Ne siler | Varsayılan |
|---|---|---|
| `purge_deleted` | Silinmiş (çöp kutusundaki) kişi ve haritalar | 30 gün |
| `purge_unclaimed` | Hesaba bağlanmamış kişi ve haritalar, ziyaretçi bu süredir gelmemişse | 365 gün |
| `prune_activity` | Eski aktivite kayıtları, hiçbir şeye bağlı olmayan eski ziyaretçiler | 730 gün |

Hepsinde `--dry-run` (yalnızca say) ve `--days N` seçenekleri vardır. Silinen kayıtlara işaret eden aktivite satırları kalır, ama ayrıntıları (isim, başlık) temizlenir.

## Üretim imajı

```bash
make image                                                     # docker build -t cosmocritica .
docker run --env-file .env.prod cosmocritica python manage.py migrate      # bilgi bankasını da doldurur
docker run --env-file .env.prod cosmocritica python manage.py seed_themes
docker run --env-file .env.prod cosmocritica python manage.py seed_legal
docker run --env-file .env.prod cosmocritica python manage.py check --deploy
docker run --env-file .env.prod -p 8000:8000 cosmocritica      # gunicorn, sağlık kontrolü /saglik/
```

İmaj çok aşamalı olarak kurulur:
1. Node, CSS, JS ve fontları derler.
2. NASA JPL `de440s.bsp` dosyası SHA-256 ile sabitlenmiş olarak indirilir.
3. Python bağımlılıkları hash'li pin'lerle kurulur.
4. Uygulama root olmayan bir kullanıcıyla çalışır.

`.env.prod` içinde şunlar gerekir: `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, `REDIS_URL`, `EMAIL_URL` (SMTP), `COSMO_SITE_DOMAIN` ve `TRUSTED_PROXY_COUNT` (önündeki ters vekil sunucu sayısı). Şehir veritabanı bir kez yüklenir: `python manage.py import_geonames`.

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
        admin_dashboard="cosmocritica.modules.astrology.admin_hooks.panels",  # yönetim özeti panelleri
        person_preview="cosmocritica.modules.astrology.admin_hooks.preview",  # admin kişi sayfası
        chart_kinds=(ChartKind("natal", "Doğum haritası", "…", "astrology:create-natal"),),
    )
)
```

Menü, "Yeni harita" seçici ve panel bu kayıttan beslenir. Modül yönetim panelindeki **Modül ayarları** ekranından açılıp kapatılabilir. Harita oluşturan servisler `charts.services.begin_chart → upsert_person → save_chart` sırasını izler. Erişim politikası (engelleme, hız sınırı, ileride kota) `begin_chart` içinde uygulanır.

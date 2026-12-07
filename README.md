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

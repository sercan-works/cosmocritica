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

## Tarot

Açılımlar kişisiz birer haritadır (`Chart`, üye sayısı 0). Paylaşım, silme, hesaba bağlama, saklama süreleri ve KVKK dışa aktarımı diğer haritalarla aynı çalışır. Dört açılım var: günün kartı (günde bir kez çekilir), üç kart, Kelt Haçı ve ilişki açılımı.

- **Görseller:** 1909 Smith–Waite destesinin kamu malı taramaları, `static/img/tarot/` altında commit'li. Yeniden üretmek için `.venv/bin/python tools/fetch_tarot_images.py` çalıştırın: Wikimedia Commons'tan indirir, SHA-256 ile doğrular ve `cwebp` ister. Ayrıntılar `THIRD_PARTY_NOTICES.md` içinde. "Rider-Waite" tescilli bir markadır, sitede kullanılmaz.
- **Metinler:** `cosmocritica/modules/tarot/kb_data/*.yaml`.
  - 78 kart sayfası ve 468 okuma metni (kart × genel/aşk/kariyer × düz/ters).
  - Ayrıca açılım, pozisyon ve desen metinleri.
  - Hepsi `review` durumunda gelir. Yayından önce tarot bilen bir editörün okuması gerekir.
- **Kart kütüphanesi:** `/tarot/kartlar/`. Yalnızca yayındaki kartlar sitemap'e girer. Diğer kartlar `noindex` döner.

```bash
.venv/bin/python manage.py seed_tarot_kb              # yapı + metin; ikinci çalıştırmada "değişiklik yok"
.venv/bin/python manage.py seed_tarot_kb --coverage   # YAML'ın ne kadarı yazılmış
```

### Yapay zekâ yorumu (isteğe bağlı)

Okur açılım sayfasında "Kartlarımı yorumla" düğmesine basarsa Claude kısa bir yorum yazar; kaynağı kartlar ve sitenin metinleridir. Yorum sayfaya akarak gelir, açılımla birlikte saklanır ve yalnızca açılımın sahibine görünür.

1. `.env` dosyasına `ANTHROPIC_API_KEY=…` yazın. Anahtar boşsa özellik görünmez.
2. `python manage.py seed_legal` çalıştırın. Bu komut "Yapay Zekâ Yorumu Açık Rıza Metni" taslağını ekler; bu metin yoksa düğme görünmez.
3. Ayarlar `COSMO_TAROT_AI_*` değişkenleriyle değiştirilir (bkz. `.env.example`).
   - Model `claude-opus-5-5`, effort `low`.
   - Site genelinde günlük tavan 300 özet.
   - Model yorumu reddederse sunucu tarafında yedek modele geçilir.

- **Veri:**
  - Gönderilenler: açılım, konu, kartlar, sitenin metinleri ve varsa soru.
  - Gönderilmeyenler: ad, e-posta, IP, hesap ve harita kimliği.
  - Soru aktivite kaydına yazılmaz.
- **Rıza:** Her açılımda ayrıca açık rıza alınır ve `ConsentRecord` olarak kaydedilir. Rıza metni ve aydınlatma metnindeki ek hukukçu onayı bekliyor. Veritabanında aydınlatma metni zaten varsa admin'den yeni sürüm yayımlanmalı; `seed_legal` var olan metne dokunmaz.
- **Maliyet:** Özet başına yaklaşık $0,02–0,04.
  - Sınırlar: kişi başına `tarot.ai` oran sınırı (saatte 10, günde 30) ve site geneli günlük tavan.
  - Her özetin gerçek token kullanımı açılımla birlikte saklanır.
  - Yönetim panelinde bugünkü, son 7 ve son 30 günün özet sayıları ile tahmini maliyet görünür.
- **Sunucu:** Üretim imajı gunicorn'u `gthread` worker'larıyla çalıştırır (`GUNICORN_THREADS`, varsayılan 8). Bir yorum akışı 10–30 saniye boyunca bütün bir worker'ı değil, tek bir iş parçacığını meşgul eder.

## Yükselenini bul

`/astroloji/yukselen-bul/`: doğum saatini bilmeyen biri için yükselen burç olasılıkları. Adımlar sırasıyla doğum hikâyesi (ezan, gün doğumu, haberin geldiği vakit), aile tarihleri, hayat olayları ve uyarlamalı sorulardır. Bütün yüzdeleri Django'dan bağımsız motor hesaplar (`cosmocritica/modules/astrology/engine/rectification/`). Saatini bilen biri aracı deneme modunda kullanabilir; gerçek yükselen sonuçla karşılaştırılır (`Rectification.true_*`).

### Yapay zekâ desteği (isteğe bağlı)

Claude iki iş yapar ve ikisi de oranları değiştirmez:

- **Hikâyeyi çevirme:** Kişinin kendi cümleleriyle yazdığı hikâyeyi önerilere dönüştürür (structured output). Motor her öneriyi denetler: alanlar geçerli mi, o vakit o gün o yerde var mı, öneri yinelenmiş mi. Kişi önerileri tek tek onaylar; onaylanmayan öneri hesaba girmez.
- **Sonucu açıklama:** Motorun sonucunu ve farkı yaratan bilgileri sade bir dille anlatır. Açıklama sonuca bağlıdır; sonuç değişirse yeniden yazdırılması gerekir.

1. `ANTHROPIC_API_KEY` tarot ve asistanla ortaktır. `python manage.py seed_legal`, "Yükselen Bulucu Yapay Zekâ Açık Rıza Metni" taslağını ekler; bu metin yoksa özellik görünmez.
2. **Kimler kullanabilir:** `COSMO_RECTIFY_AI_AUDIENCE=staff` (varsayılan) seçiliyse site sahibi ve izni olan hesaplar kullanabilir. İzin admin'de "astrology | yükselen bulma | Yükselen bulucuda yapay zekâ desteğini kullanabilir" olarak verilir. `public` seçilirse anonim ziyaretçiler dahil herkes kullanabilir.
3. Ayarlar `COSMO_RECTIFY_AI_*` değişkenleriyle değiştirilir: model `claude-opus-5-5`, effort `low`, yedek modele geçiş açık.

- **Veri:**
  - Gönderilenler: hikâyenin metni; açıklama için burç yüzdeleri, saat aralıkları, doğum hikâyesi cümleleri ve sorulara verilen cevaplar.
  - Gönderilmeyenler: ad, doğum tarihi ve yeri, hesap ve ziyaretçi kimliği.
  - Yakınlar ve hayat olayları yalnızca "aile" ve "hayat olayı" diye, ayrıntısız anılır.
  - Hikâyenin metni saklanmaz. Öneriler kısa alıntılarıyla, açıklama ve token kullanımı ise `Rectification.ai` alanında tutulur.
- **Rıza:** Oturum başına bir kez alınır, `ConsentRecord` olarak kaydedilir ve `Rectification.ai_consent_at` alanına yazılır. Aydınlatma metni taslağına yükselen bulma satırları eklendi. Veritabanındaki aydınlatma metni için admin'den yeni sürüm yayımlanmalı; `seed_legal` var olan metne dokunmaz.
- **Maliyet:** Hikâye okuma ve açıklama çağrılarının her biri yaklaşık $0,01–0,03 tutar.
  - Sınırlar: `rectify.ai` oran sınırı (saatte 20, günde 60), site geneli günlük 300 çağrı ve oturum başına 5 hikâye okuma.

### Kalibrasyon ve ağırlıklar

Doğum saati kayıtlı biri aracı kullanırsa oturum deneme modunda çalışır: saat hesaba katılmaz ve sonunda gerçek yükselen tahminle karşılaştırılır. Bu oturumlar aracın ne kadar iyi tahmin ettiğini ölçmeye yarar.

- **Rapor:** Admin → Yükselen bulma oturumları → "Kalibrasyon raporu" (`/yonetim/astrology/rectification/rapor/`). Rapor şunları gösterir:
  - isabet: ilk tahmin ve ilk üç;
  - bilgi kazancı: verilen bilgilerin başlangıç paylarına göre doğru burca kaç bit kattığı;
  - güvenilirlik tablosu;
  - her sorunun ve kaynağın doğru burcun payını kaç puan değiştirdiği.
  
  Sorular durumlarıyla işaretlenir: "işe yarıyor", "etkisiz", "yanıltıyor", "çoğu bilmiyor", "az veri". Rapor yalnızca kayıtlı sonuçları okur; sayfa açılırken yeniden hesap yapılmaz.
- **Ağırlık ayarı:** `python manage.py rectify_calibrate` komutu deneme oturumlarını güncel motorla yeniden hesaplar. Sonra dört kanıt türü için birer ağırlık bulur: doğum hikâyesi, aile, hayat olayları ve sorular. Sonuç **etkin olmadan** "Yükselen bulucu ayarları" altına kaydedilir. Komut, oturumları katmanlara ayırarak çapraz doğrulama yapar. 30 oturumdan azıyla ya da ayrılan veride kazanç yoksa sonuç "önerilmez" diye işaretlenir. `--dry-run` seçeneği hiçbir şey kaydetmez.
- **Uygulama:** Ayar admin'de incelenir ve "Etkinleştir" ile devreye alınır. Aynı anda yalnızca bir ayar etkin olabilir. Etkin ayar yoksa bütün ağırlıklar 1 olur. Ayar elle de yazılabilir: ağırlıklar ve "Sorulmayacak sorular" seçilir. Kapatılan soru yeni oturumlarda sorulmaz, ama önceden verilmiş cevaplar sayılmaya devam eder. Her sonuç, kullanılan ağırlıkları ve başlangıç paylarını raporuyla birlikte saklar.

## AI asistan (özel)

`/asistan/`: site sahibi ve yetki verilen hesaplar için Human Design ve astroloji sohbeti. Claude haritaları kendisi hesaplamaz. Sitenin motorlarını çalıştıran araçları çağırır: kişi listesi, şehir arama, doğum haritası, transit, sinastri, HD haritası, HD transiti, HD kompozit/penta ve site metinleri. Döngü Django içinde Messages API ile çalışır (`cosmocritica/assistant/`).

1. `ANTHROPIC_API_KEY` tarot ile ortaktır. Anahtar boşsa sayfa açılır ama mesaj gönderilemez.
2. **Yetki:** Süper kullanıcılar her zaman kullanabilir. Başka bir hesaba açmak için admin'de hesabın ya da grubun izinlerine "assistant | sohbet | AI asistanı kullanabilir" eklenir. Yetkisi olmayan hesaplar 404 alır. Yetkili hesapların panel menüsünde "AI asistan" bağlantısı görünür.
3. Ayarlar `COSMO_ASSISTANT_*` değişkenleriyle değiştirilir (bkz. `.env.example`).
   - Model ve derinlik sohbet başında seçilir ve sohbet boyunca değişmez. Model: Claude Sonnet 5.5 (varsayılan, `COSMO_ASSISTANT_MODEL`) ya da Claude Opus 5.5. Derinlik: Standart (effort `medium`) ya da Derin analiz (`high`).
   - Listeye yeni bir model eklemek için `COSMO_ASSISTANT["models"]` içine adı ve fiyatları yazılır. Maliyet her sohbetin kendi modelinin fiyatıyla hesaplanır. Varsayılan model listede yoksa `manage.py check` hata verir.
   - Hesap başına günde 100 mesaj. Mesaj başına en çok 8 araç turu; sonrasında model araçsız yanıt verir.

- **Harita sayfasından:** Yetkili hesap kendi Human Design (kişisel, ilişki, penta) ya da astroloji (doğum haritası, sinastri) haritasının sayfasında "AI ile incele" düğmesini görür. Düğme asistanı o haritaya göre hazırlanmış bir soruyla açar. Soru düzenlenebilir; model ve derinlik seçildikten sonra gönderilir. Kişilerin kimlikleri ilk mesajın bağlamına eklenir, böylece Claude doğru haritayı adından tahmin etmek zorunda kalmaz.
- **Veri:** Asistan yalnızca soran hesabın kendi kişilerini görür. Sohbete yazılan doğum bilgileri bellekte hesaplanır, kaydedilmez. Araç sonuçlarında koordinat ve doğum yeri yoktur. Gönderilenler: mesajlar, kişi adları, doğum tarihi/saati ve hesaplanan harita bilgileri.
- **Rıza:** Asistan yalnızca site sahibi ve yetki verilen hesaplar için olduğundan rıza adımı yoktur. Başkalarının verilerinin yurt dışına (Anthropic, ABD) aktarılması için hukukçu görüşü alınmalıdır.
- **Geçmiş:** Mesajlar API'ye giden ve gelen hâliyle, yalnızca sona eklenerek saklanır (`assistant.Message`). Claude'un düşünme blokları ancak geçmiş değişmezse geçerli kalır. Bu yüzden sistem talimatı (`prompts.py`) ve araç listesi istek başına değiştirilmez; tarih her mesajın içinde gider.
- **Maliyet:** Her sohbetin token kullanımı ve tahmini maliyeti admin'de "AI asistan → Sohbetler" altında görünür. Okuma yalnızca dökümdür; düzenleme yoktur.

## Yönetim paneli

`/yonetim/` (Unfold). Personel hesapları için iki adımlı doğrulama zorunludur (`COSMO_REQUIRE_STAFF_MFA`).

- **Genel bakış:** bugünkü ve son 7 günlük harita, kişi, ziyaretçi ve üye sayıları; 14 günlük harita grafiği; harita türleri; son kişiler (modül özetiyle); son hareketler; en çok girilen doğum yerleri; modüllerin panelleri (HD tip ve otorite, astroloji burç dağılımları; tarot için son 30 günün açılımları, en çok çıkan kartlar, yapay zekâ özetleri ve tahmini maliyet); bilgi bankasında en çok arananlar. Beş dakikada bir yenilenir ve en fazla 18 sorgu kullanır.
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

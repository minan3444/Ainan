# Ainan — AI destekli, sektörden bağımsız test otomasyon platformu (terminal komutu: tap)
Hedef: on-prem / kapalı ağda, banka dahil kurumsal kullanım.
Kararlar ve tehdit modeli: docs/adr.md

## Mimari
Modüler monolit + Clean Architecture: backend/app/{domain, application, adapters, api}.
- adapters: persistence (veritabanı), access (kimlik, sır, izin, denetim), running (koşum, ajan, cihaz, kayıt),
  connectors (entegrasyon, bildirim, eklenti), assistant (yapay zekâ), ops (ayar dosyaları, log, yedek, rapor).
- cli: komutlar (common, admin, execution, server, assistant). `python -m app.cli`.
- api: REST uçları, konu başına bir dosya (main.py yalnız uygulamayı kurar); api/static tarayıcıya giden dosyalar. arayüzün tek .js dosyası desk.js'tir ve
  frontend/'den üretilir (elle düzenlenmez).
- frontend/src (tek React uygulaması): app (çerçeve, menü, sayfa geçişi), routes (her adresin verisini yükler), pages (ekranlar, konu klasörlerinde),
  components (ortak parçalar), domain (sabit tanımlar), lib (sunucu istekleri, oturum, uyarı pencereleri), theme. Değişince `cd frontend; npm run build`.
- backend/tests: unit, integration, ui (tarayıcılı), fixtures. Örnek senaryo: examples/.
Yeni dosya konusuna uyan klasöre konur.
Bağımlılık yönü içe doğru: domain hiçbir adapter veya SDK import etmez.

## Kurallar
1. AI/LLM asla pass/fail kararı vermez.
2. LLM'e yalnızca adapters/assistant/llm üzerinden erişilir.
3. Sırlar ve girilen değerler koda, loga, git'e yazılmaz.
4. İzin listesinde olmayan adrese gidilmez (config/tap.yaml); varsayılan kapalı.
5. Her özellik testle gelir; testler yeşil olmadan commit yok. Testi gevşeterek "düzeltme" yok.
6. Onaysız yeni bağımlılık, indirme veya mimari değişiklik yok.
7. Gereksiz dosya ve boş klasör açma; klasör ihtiyaç olunca oluşur.
   Kesin karar (25.12.2026, kullanıcı): arayüz React + Material UI (26.12'de tamamlandı); yeni ekran MUI bileşeniyle yazılır.
8. Kapsam dışı: agentic. Oracle Forms sonraki iş. Mobil: adapters/running/runners/mobile.py + adapters/running/devices.py (Appium).

## Kullanıcı
Yanıtlar kısa, sade Türkçe; ne yapıldığını ve nasıl çalıştırılacağını söyle. Her adımdan sonra anlamlı açıklamayla commit edip origin/main'e push et.

## Komutlar (PowerShell)
    python -m pytest -q
    .\tap run examples\login.yaml    # çıkış: 0 geçti, 1 kaldı, 2 hata
    .\tap init                      # veritabanı kur / güncelle
    .\tap user AD --role admin      # parola sorulur (en az 12 karakter)
    .\tap serve                     # http://127.0.0.1:8000
    .\tap db                        # veritabanı bağlantısını dene (.env; örnek .env.example)
    .\tap plan "gece" --junit r.xml # planı koş (CI); çıkış 0 = hepsi geçti
    .\tap cleanup                   # eski ekran görüntülerini sil (retention_days)
    .\tap ldap [kullanıcı]          # LDAP ayarını dene
    .\tap plugins                   # eklenti özetleri (config/tap.yaml plugins)
    .\tap serve --host 0.0.0.0 --cert c.pem --key k.pem   # ağa açma (HTTPS zorunlu)
    .\tap agent --server https://sunucu:8443              # uzak koşum makinesi (TAP_AGENT_TOKEN); --record: kayıt
    .\tap record <adres> --out x.yaml                     # kayıtla senaryo
    .\tap backup <klasör> / .\tap restore <dosya>          # yedek / geri yükleme
Kurulum ve yedekleme: docs/KURULUM.md

Migration tipleri taşınabilir olmalı (Unicode, Timestamp, Identity); test_database.py her veritabanı için betik üretir.

## Yapay zekâ
Sağlayıcılar adapters/assistant/llm.py içinde; yeni sağlayıcı = yeni sınıf + PROVIDERS kaydı. Testlerde gerçek API çağrısı yok.
İzinli adresler ve kurum sertifikası: config/tap.yaml (llm_allowed_urls, llm_ca_file).

Ekip ayrımı: ekibe ait yeni bir model `db.SCOPED` listesine eklenir ve test_teams.py ile izolasyonu test edilir.

## Kayıt (her adımda zorunlu)
Her iş adımından sonra step.log'a bir satır eklenir; etkilenen belgeler (README, adr, KURULUM, bu dosya) aynı commit'te güncellenir.

## Loglama
stdlib `logging`, "tap" logger; mesaj sabit olay adı, ayrıntı `extra={"data": {...}}`.
Çıktı: logs/tap.jsonl (JSON satırları, run_id ile). Sır ve girilen değer asla yazılmaz.

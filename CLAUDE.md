# Believe AI — AI destekli, sektörden bağımsız test otomasyon platformu (terminal komutu: tap)
Hedef: on-prem / kapalı ağda, banka dahil kurumsal kullanım.
Plan: docs/blueprint.md · Durum: docs/progress.md · Kararlar ve tehdit modeli: docs/adr.md

## Mimari
Modüler monolit + Clean Architecture: backend/app/{domain, application, adapters}; api (REST + dashboard, api/static: bağımlılıksız HTML/CSS/JS).
Bağımlılık yönü içe doğru: domain hiçbir adapter veya SDK import etmez.

## Kurallar
1. AI/LLM asla pass/fail kararı vermez.
2. LLM'e yalnızca adapters/llm üzerinden erişilir.
3. Sırlar ve girilen değerler koda, loga, git'e yazılmaz.
4. İzin listesinde olmayan adrese gidilmez (config/tap.yaml); varsayılan kapalı.
5. Her özellik testle gelir; testler yeşil olmadan commit yok. Testi gevşeterek "düzeltme" yok.
6. Onaysız yeni bağımlılık, indirme veya mimari değişiklik yok.
7. Gereksiz dosya ve boş klasör açma; klasör ihtiyaç olunca oluşur.
8. Kapsam dışı (MVP): mobil, cihaz çiftliği, görsel test, agentic. Oracle Forms sonraki iş (docs/progress.md).

## Kullanıcı
Yanıtlar kısa, sade Türkçe; ne yapıldığını ve nasıl çalıştırılacağını söyle. Commit için onay iste.

## Komutlar (PowerShell)
    python -m pytest -q
    .\tap run tests\login.yaml      # çıkış: 0 geçti, 1 kaldı, 2 hata
    .\tap init                      # veritabanı kur / güncelle
    .\tap user AD --role admin      # parola sorulur (en az 12 karakter)
    .\tap serve                     # http://127.0.0.1:8000
    .\tap db                        # veritabanı bağlantısını dene (.env; örnek .env.example)
    .\tap plan "gece" --junit r.xml # planı koş (CI); çıkış 0 = hepsi geçti
    .\tap cleanup                   # eski ekran görüntülerini sil (retention_days)
    .\tap ldap [kullanıcı]          # LDAP ayarını dene
    .\tap plugins                   # eklenti özetleri (config/tap.yaml plugins)
    .\tap serve --host 0.0.0.0 --cert c.pem --key k.pem   # ağa açma (HTTPS zorunlu)
    .\tap agent --server https://sunucu:8443              # uzak koşum makinesi (TAP_AGENT_TOKEN)
Kurulum ve yedekleme: docs/KURULUM.md

Migration tipleri taşınabilir olmalı (Unicode, Timestamp, Identity); test_database.py her veritabanı için betik üretir.

## Yapay zekâ
Sağlayıcılar adapters/llm.py içinde; yeni sağlayıcı = yeni sınıf + PROVIDERS kaydı. Testlerde gerçek API çağrısı yok.
İzinli adresler ve kurum sertifikası: config/tap.yaml (llm_allowed_urls, llm_ca_file). Bağlantı adımları: docs/blueprint.md 20.b.

Ekip ayrımı: ekibe ait yeni bir model `db.SCOPED` listesine eklenir ve test_teams.py ile izolasyonu test edilir.

## Kayıt (her adımda zorunlu)
Her iş adımından sonra step.log'a bir satır eklenir; etkilenen belgeler (progress, adr, blueprint, bu dosya) aynı commit'te güncellenir.

## Loglama
stdlib `logging`, "tap" logger; mesaj sabit olay adı, ayrıntı `extra={"data": {...}}`.
Çıktı: logs/tap.jsonl (JSON satırları, run_id ile). Sır ve girilen değer asla yazılmaz.

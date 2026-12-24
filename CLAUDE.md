# tap — AI destekli, sektörden bağımsız test otomasyon platformu
Hedef: on-prem / kapalı ağda, banka dahil kurumsal kullanım.
Plan: docs/blueprint.md · Durum: docs/progress.md · Kararlar ve tehdit modeli: docs/adr.md

## Mimari
Modüler monolit + Clean Architecture: backend/app/{domain, application, adapters}; api Faz 3'te.
Bağımlılık yönü içe doğru: domain hiçbir adapter veya SDK import etmez.

## Kurallar
1. AI/LLM asla pass/fail kararı vermez.
2. LLM'e yalnızca adapters/llm üzerinden erişilir.
3. Sırlar ve girilen değerler koda, loga, git'e yazılmaz.
4. İzin listesinde olmayan adrese gidilmez (config/tap.yaml); varsayılan kapalı.
5. Her özellik testle gelir; testler yeşil olmadan commit yok. Testi gevşeterek "düzeltme" yok.
6. Onaysız yeni bağımlılık, indirme veya mimari değişiklik yok.
7. Gereksiz dosya ve boş klasör açma; klasör ihtiyaç olunca oluşur.
8. Kapsam dışı (MVP): Oracle Forms, mobil, cihaz çiftliği, görsel test, agentic.

## Kullanıcı
Yanıtlar kısa, sade Türkçe; ne yapıldığını ve nasıl çalıştırılacağını söyle. Commit için onay iste.

## Komutlar (PowerShell)
    python -m pytest -q
    .\tap run tests\login.yaml      # çıkış: 0 geçti, 1 kaldı, 2 hata

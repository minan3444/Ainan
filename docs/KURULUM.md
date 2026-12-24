# Kurulum (Windows ve Linux)

Denenme durumu: Windows'ta SQLite ile geliştirme bilgisayarında çalıştırıldı. Linux, Docker, sunucu veritabanları,
gerçek sertifika ve internetsiz kurulum **henüz denenmedi**.

## 1. Internetsiz pakedi hazırlama (internetli, sunucuyla aynı işletim sistemi ve Python 3.12 olan makinede)
    pip download -r requirements.lock -d paket/            # veritabanı sürücüsü ekleyin: psycopg[binary] | pyodbc | pymysql | oracledb
    python -m playwright install chromium                  # yalnız Edge/Chrome yoksa; klasör: ms-playwright
`paket/`, proje klasörü (ve gerekiyorsa `ms-playwright`) sunucuya taşınır. Dosya özetlerini (SHA-256) karşılaştırın.

## 2. Kurulum
Windows (PowerShell):

    python -m venv .venv
    .\.venv\Scripts\pip install --no-index --find-links paket -r requirements.lock
    Copy-Item .env.example .env
    .\.venv\Scripts\Activate.ps1
    .\tap init
    .\tap user <yonetici-adi> --role admin

Linux:

    python3 -m venv .venv && . .venv/bin/activate
    pip install --no-index --find-links paket -r requirements.lock
    cp .env.example .env && cp deploy/tap.linux.yaml config/tap.yaml
    export PYTHONPATH=backend
    python -m app.cli init && python -m app.cli user <yonetici-adi> --role admin

## 3. Ayarlar
- `.env`: veritabanı ve sırlar (her tür için alanlar dosyada açıklanmıştır). Kontrol: `tap db`
- `config/tap.yaml`: izinli adresler, `server_names`, LDAP, yapay zekâ adresleri, saklama süresi, eklentiler
- 40 kullanıcı için sunucu veritabanı (PostgreSQL, SQL Server, MySQL, Oracle) kullanın.

## 4. Ağa açma (HTTPS zorunlu)
    tap serve --host 0.0.0.0 --port 8443 --cert sunucu.pem --key sunucu.key
Sertifikayı kurum verir. Güvenlik duvarında yalnız bu portu açın. Sertifikasız ağa açma reddedilir.

## 5. Servis olarak çalıştırma
- Linux: `deploy/tap.service`
- Windows: Görev Zamanlayıcı'da "bilgisayar açılışında", yetkisi kısıtlı bir servis hesabıyla,
  program `.venv\Scripts\python.exe`, bağımsız değişken `-m app.cli serve ...`, başlangıç klasörü proje kökü,
  ortam değişkeni `PYTHONPATH=<kök>\backend`.
- Docker: `deploy/compose.yaml`

## 6. Uzak koşum makineleri
Arayüz: Yönetim > Anahtar oluştur. Makinede projeyi kurun (veritabanı gerekmez), `.env` içine `TAP_AGENT_TOKEN=...`,
`config/tap.yaml` içine izinli adresleri yazın, sonra `tap agent --server https://sunucu:8443 --slots 2`.

## 7. Yedekleme ve geri yükleme
Birlikte yedekleyin: veritabanı (kurumun yedekleme aracı; SQLite'ta servis durdurulup `data/tap.db`),
`data/master.key` veya `TAP_MASTER_KEY` (yoksa kayıtlı API anahtarı çözülemez), `.env`, `config/`, `plugins/`, `artifacts/`.
Anahtarı veritabanı yedeğinden ayrı saklayın. Geri yükledikten sonra `tap init` (şemayı günceller) ve bir örnek koşum.

## 8. Yükseltme
Yedek alın, servisi durdurun, yeni dosyaları koyun, paketleri kurun, `tap init`, servisi başlatın.

## Bankaya sorulacaklar
İşletim sistemi, veritabanı, sunucu adı ve sertifika, LDAP adresi ve grup adları, ekran adresleri, yedekleme yöntemi.

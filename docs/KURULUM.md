# Kurulum (Windows ve Linux)

Denenme durumu (25.12.2026): Windows'ta SQLite ve aynı bilgisayardaki SQL Server 2022; Windows'ta indirilen paket
klasöründen temiz kurulum; SQLite yedeği ve geri dönüşü; Linux kapsayıcısında (Docker) PostgreSQL ile kurulum, giriş ve koşum.
**Henüz denenmedi:** gerçek Linux sunucusu (servis dosyası), ayrı veritabanı sunucusu, gerçek sertifika, internetsiz makine.

İlk açılışta tarayıcı yavaşsa ilk test süre aşımıyla kalabilir; `config/tap.yaml` içinde `timeout_ms: 15000` yapın.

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

## 3.b SQL Server (ayrı veritabanı sunucusunda)
Veritabanı yöneticisi (DBA) boş bir veritabanı ve yalnız ona yetkili bir hesap açar:

    CREATE DATABASE ainan;
    ALTER DATABASE ainan SET READ_COMMITTED_SNAPSHOT ON;   -- okuyanlar yazanları beklemesin
    CREATE LOGIN ainan_app WITH PASSWORD = '<güçlü parola>';
    USE ainan; CREATE USER ainan_app FOR LOGIN ainan_app; ALTER ROLE db_owner ADD MEMBER ainan_app;

Uygulama sunucusuna Microsoft "ODBC Driver 17 for SQL Server" (veya 18) ve `pyodbc` kurulur.
Linux'ta sürücü Microsoft'un paket deposundaki `msodbcsql17` / `msodbcsql18` paketidir.

`.env`:

    DB_TYPE=mssql
    DB_HOST=sqlsunucu.kurum.local
    DB_PORT=1433
    DB_NAME=ainan
    DB_USER=ainan_app          # boş bırakılırsa Windows kimliği (yalnız Windows sunucuda)
    DB_PASSWORD=<parola>
    DB_ODBC_DRIVER=            # 18 kullanılıyorsa: ODBC Driver 18 for SQL Server

Bağlantı şifrelidir ve sunucu sertifikası doğrulanır; kurum kök sertifikası uygulama sunucusunda güvenilir olmalıdır.
Güvenlik duvarında uygulama sunucusundan veritabanı sunucusuna 1433 portu açılır. Sonra: `tap db` ve `tap init`.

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
**Kolay yol (Windows):**
1. Sunucu bilgisayarında `aga-acik-baslat.cmd` dosyasına çift tıklayın. Sertifikayı üretir, `data/uzak-makine.zip`
   paketini hazırlar ve sunucuyu `https://<adres>:8443` olarak açar. Güvenlik duvarı sorarsa yalnız özel ağlara izin verin.
2. Uygulamada Ayarlar > Anahtar oluştur (her makineye ayrı anahtar).
3. Paketi uzak bilgisayara kopyalayıp açın (Python 3.12 ve Chrome veya Edge kurulu olmalı), `uzak-makine-baslat.cmd`
   dosyasına çift tıklayın. İlk seferde adresi, anahtarı ve tarayıcıyı sorar; sonra sormaz (`.env`).
   İnternetsiz kurulumda `paket/` klasörünü de yanına koyun.

Kurum sertifikanız varsa `deploy/certs/sunucu.pem` ve `sunucu.key` olarak koyun (adlar sertifikada yazmalı).
Kendi ürettiği sertifika için tarayıcı ilk girişte uyarı gösterir. İzinli adresler değişirse paketi yeniden kopyalayın.

**Tarayıcı seçimi:** Testler, Test setleri ve test sayfasındaki **Tarayıcı** kutusu (Chrome / Edge). Planda da
seçilebilir (gece koşumları için). Öncelik: koşumda seçilen, plan, ortam (Ayarlar > Ortamlar), koşan makinenin ayarı.
Seçilen tarayıcı kurulu değilse
koşum, kurulu bir makine çıkana kadar sırada bekler.

**Elle:**
Arayüz: Ayarlar > Anahtar oluştur. Makinede projeyi kurun (veritabanı gerekmez), `.env` içine `TAP_AGENT_TOKEN=...`,
`config/tap.yaml` içine izinli adresleri yazın, sonra `tap agent --server https://sunucu:8443 --slots 2`.

## API testi ve API yanıtı doğrulama
**Tarayıcısız API testi:** test ekranında Tür = **API (tarayıcısız)** (YAML: `platform: api`). Yalnız aşağıdaki adım
kullanılır; çerezler adımlar arasında korunur, web koşabilen her makine bu testleri de alır. Parola veya erişim
anahtarı gereken servislerde başlığa (`headers`) veya gövdeye yalnız `{{secret:ad}}` yazılır:
```yaml
    headers:
      Authorization: "Bearer {{secret:servis}}"
```
Sırrı yönetici sunucuda tanımlar: `config/tap.yaml` → `secrets: { servis: ["api.banka.local"] }` ve ortam değişkeni
`TAP_SECRET_SERVIS`. Sır yalnız bu siteye ve yalnız https ile (bu bilgisayar hariç) gönderilir; kayıtlarda görünmez.
Yetki, çerez ve anahtar başlıklarına elle değer yazılamaz. Gövdeye gerçek parola yazmayın; her zaman sır kullanın.

```yaml
  - action: assert_response
    url: "{{base_url}}/api/musteri/1"
    method: GET              # GET | POST | PUT | PATCH | DELETE
    status: 200              # boşsa 200
    value: "aktif"           # yanıtta geçmesi beklenen metin (isteğe bağlı)
```
Web senaryosunda istek tarayıcının çerezleriyle gider (önceki adımlarda giriş yapılmışsa oturumlu olur). Adres `allowed_hosts`
listesinde olmalı, yönlendirme izlenmez. Mobil senaryolarda kullanılamaz.

## Yedek alma ve geri dönüş
```
tap backup D:\yedek            # veritabanı (SQLite) + koşum kanıtları + ayar kopyası; uygulama açıkken de alınabilir
tap restore D:\yedek\tap-yedek-....zip [--force]   # uygulama KAPALIYKEN; ardından: tap init
```
- **Ana anahtar** (`data/master.key` veya `TAP_MASTER_KEY`) yedeğe girmez; ayrıca ve güvenli saklayın, yoksa kayıtlı
  API anahtarı çözülemez. Tek dosyada istiyorsanız `--with-key` (dosyayı ona göre koruyun).
- PostgreSQL / SQL Server / MySQL / Oracle veritabanı bu komutla yedeklenmez; veritabanının kendi aracını kullanın.
- Geri yüklemede var olan veritabanı silinmez, `.eski` uzantısıyla saklanır. Ayar dosyası geri yazılmaz.

## Kayıt ederek senaryo oluşturma
**Uygulama içinden:** Testler → **Kayıt ile oluştur**. Kayıt bitince senaryo düzenleyicide açılır; inceleyip
**Kaydet**'e basın. Tasarımcı yetkisi gerekir.

- **Web:** "Bu bilgisayar" seçeneği yalnız uygulamayı sunucunun kendi ekranından kullanırken görünür
  (`local_recording`). Kendi bilgisayarınızdan çalışıyorsanız orada `tap agent --server ... --record` çalıştırın ve
  listeden makinenizi seçin. `--record` verilmeyen makinede tarayıcı açtırılamaz; verilen makinede **ekipteki her
  tasarımcı** izinli bir adres için pencere açtırabilir, bu yüzden yalnız kendi makinenizde ve kayıt yapacakken açın.
- **Android / iOS:** cihazı seçip **Cihazı bağla** deyin. Ekrana tıklayınca seçili işlem (Tıkla / Yaz / Doğrula)
  cihazda uygulanır ve başarılıysa adım olur. Parola alanına değer yazılmaz; `secrets:` altında uygulamaya bağlı
  (`mobile/<paket>`) bir gizli değer seçilir. Cihaz kayıt boyunca ayrılır; 5 dakika işlem yoksa bırakılır. Ekran
  görüntüsü yalnız size gösterilir, saklanmaz. Cihaz, sunucunun ayarında tanımlı olmalıdır (`devices`); başka
  makinedeyse Appium'a `https` ile bağlanılır.

**Komut satırından:**
`.\tap record https://test.kurum.local/giris --out giris.yaml --name "Giriş"` bir tarayıcı açar. Ekranı
normal kullanın; **Alt + tıklama** doğrulama ekler (rakamlı veya tekrar eden yazıda "bu yerde bu değer olmalı", diğerlerinde "görünür olmalı"); bitince pencereyi kapatın. Dosyanın
içeriğini web ekranında **Yeni test → YAML** alanına yapıştırabilirsiniz.
- Komut, ekranı olan bilgisayarda çalışır (kullanıcının kendi bilgisayarında kurulu olmalı) ve adres `allowed_hosts`
  listesinde olmalıdır.
- Parola ve benzeri alanlar `{{secret:ad}}` olarak yazılır; diğer yazdıklarınız dosyada görünür, gerçek müşteri
  verisi kullanmayın. iframe içindeki işlemler kaydedilmez.

## Tekrar deneme ve bildirim
- `retries: 1` — kalan test bir kez daha denenir. İkinci denemede geçerse pipeline geçer; test sonuçta "2. deneme"
  diye işaretlenir ve Genel bakışta **kararsız** listesine girer. Hata (error) tekrar denenmez. Varsayılan 0.
- `notify:` — set veya plan bitince kalan ya da atlanan varsa bir kez bildirim gider. Mesajda yalnız sayılar ve test
  adları vardır. Teams adresi `.env` içine `TAP_NOTIFY_WEBHOOK`, SMTP parolası `TAP_SMTP_PASSWORD` olarak yazılır.
  Ayarlar sunucudaki `config/tap.yaml` dosyasından okunur (uzak makinede gerekmez; `retries` ise koşan makineden okunur).

Ekran kaydı (video) ve Playwright trace **bilerek yok**: girilen parola ve müşteri verisi kayda geçerdi.

## Mobil (Android ve iOS)
Testler [Appium 2](https://appium.io) sunucusu üzerinden koşar. Appium ve sürücüleri bu projeyle gelmez; cihazın
bağlı olduğu makineye kurulur.

| Platform | Cihazın bağlı olduğu makinede gereken |
|---|---|
| Android | Node.js, Appium, `appium driver install uiautomator2`, Android SDK (adb, emülatör) |
| iOS | **macOS** ve Xcode, Appium, `appium driver install xcuitest` (gerçek cihaz için Apple geliştirici imzası) |

1. Cihazı bağlayın veya emülatörü/simülatörü açın, `appium` sunucusunu başlatın.
2. **Uygulamadan (önerilen):** yönetici **Cihazlar** ekranında ad, platform, Appium adresi ve uygulama kimliğini
   girip **Bağlantıyı dene** der. Bu cihazları sunucu kullanır. Appium başka makinedeyse adres `https` olmalıdır.
   Durum sütununda "Hazır" yalnız Appium'un yanıt verdiğini gösterir; cihazın bağlı olduğunu deneme doğrular.
   **Ayar dosyasından:** uzak koşum makinesine bağlı cihazlar o makinedeki `config/tap.yaml` içine yazılır:
```yaml
devices:
  pixel-emulator:
    platform: android
    server: http://127.0.0.1:4723
    capabilities: {"appium:udid": "emulator-5554", "appium:appPackage": "com.kurum.mobil",
                   "appium:appActivity": ".MainActivity"}
  iphone-15:
    platform: ios
    server: http://127.0.0.1:4724
    capabilities: {"appium:udid": "00008110-XXXX", "appium:bundleId": "com.kurum.mobil"}
```
3. Cihazlar sunucunun kendisinde değilse o makineyi uzak koşum makinesi yapın (`tap agent`, bölüm 6). Ajan yalnız
   boş cihazı olan platformun işlerini alır. `--slots` sayısını cihaz sayısı kadar verin.
4. Uygulama dosyası (.apk / .app) ortama göre değişiyorsa ortam değişkeni `android_app` / `ios_app` olarak yazın.
5. Gizli değer yalnız bağlı olduğu uygulama öndeyken yazılır: `secrets:` altında adres olarak `mobile/com.kurum.mobil`.
6. Ekran görüntüsü varsayılan kapalıdır: mobilde girilen değerler maskelenemez. Yalnız test verisiyle çalışan
   cihazda `screenshots: true` yapın.

Başka makinedeki Appium'a yalnız `https` ile bağlanılır. Anahtar isteyen bulut cihaz hizmetleri henüz desteklenmez.
Cihazı olan makine yoksa mobil koşum sırada bekler; `tap plan` 2 dakika sonra hata ile çıkar.

## 7. Yedekleme ve geri yükleme
Birlikte yedekleyin: veritabanı (kurumun yedekleme aracı; SQLite'ta servis durdurulup `data/tap.db`),
`data/master.key` veya `TAP_MASTER_KEY` (yoksa kayıtlı API anahtarı çözülemez), `.env`, `config/`, `plugins/`, `artifacts/`.
Anahtarı veritabanı yedeğinden ayrı saklayın. Geri yükledikten sonra `tap init` (şemayı günceller) ve bir örnek koşum.

## 8. Yükseltme
Yedek alın, servisi durdurun, yeni dosyaları koyun, paketleri kurun, `tap init`, servisi başlatın.

## Bankaya sorulacaklar
İşletim sistemi, veritabanı, sunucu adı ve sertifika, LDAP adresi ve grup adları, ekran adresleri, yedekleme yöntemi.

## Yapay zekâ asistanını bağlama (MCP)

1. Ayarlar sayfasında bir **pipeline anahtarı** oluşturun (tek ekip, 1 yıl geçerli). Anahtar bir kez gösterilir.
2. Asistanınızın MCP ayarına adresi ve başlığı yazın: `https://<sunucu>/api/mcp` ve `Authorization: Bearer <anahtar>`.
3. Asistan yapabilir: testleri ve planları listelemek, plan başlatmak, sonucu okumak. Senaryo içeriği ve ekran görüntüsü verilmez.

Not: gerçek bir MCP istemcisiyle henüz denenmedi.

## Sunucuda paralel koşum

`config/tap.yaml` içinde `server_parallel: 3` gibi bir sayı yazın (1–8) ve uygulamayı yeniden başlatın.

## Diğer tarayıcılar, görüntü karşılaştırma, erişilebilirlik

- Firefox ve Safari motoru için: `python -m playwright install firefox webkit`. Ortam ayarından seçilir.
- İnternetsiz sunucuda bu klasörler de (`ms-playwright`) kurulum paketine eklenmelidir. Docker imajında hazırdır.
- Görüntü referansları `data/baselines` altındadır; yedeğe dahil edin. Referans, koşumun yapıldığı makinede tutulur.
- İsteğe bağlı ayarlar (`config/tap.yaml`): `browser: chromium`, `visual_tolerance: 0.1` (farklı piksel yüzdesi), `baseline_dir: data/baselines`.
- Erişilebilirlik denetimi axe-core 4.10.2 (MPL-2.0) ile yapılır; yalnız ana sayfayı denetler, iç çerçeveleri (iframe) değil.

## İzin verilen siteler (arayüzden)
Testler ve entegrasyonlar yalnız izinli adreslere gider. Varsayılan olarak liste yalnız `config/tap.yaml` dosyasından
değişir. Arayüzden de eklemek için dosyaya `allowlist_editable: true` yazıp uygulamayı yeniden başlatın;
sonra yönetici **Ayarlar → İzin verilen siteler** ekranından ekler ve siler (yeniden başlatma gerekmez).
`*`, `localhost`, döngü ve bağlantı-yerel IP adresleri arayüzden eklenemez; her değişiklik denetim kaydına yazılır.
Uzak koşum makineleri kendi `tap.yaml` listesini kullanır. Banka kurulumunda bu ayarı kapalı tutmanız önerilir.

## Entegrasyonlar sayfasından Jira, Teams, e-posta ve LDAP
1. Sunucu adını izinli yapın: **İzin verilen siteler** (tür: Entegrasyon sunucusu) veya `config/tap.yaml` → `integration_hosts`.
2. **Entegrasyonlar** sayfasında formu doldurup **Kaydet**, sonra **Bağlantıyı dene**.

| Entegrasyon | Bağlantı yolu (en çok iki) |
|---|---|
| Jira | Server / Data Center (erişim anahtarı) veya Cloud (e-posta + API anahtarı) |
| E-posta | STARTTLS veya SSL/TLS |
| LDAP | LDAPS veya STARTTLS |
| Teams | Webhook adresi (https) |

Anahtar ve parolalar veritabanında şifreli durur ve ekranda bir daha gösterilmez. `config/tap.yaml` içinde `ldap` veya
`notify.smtp` bölümü varsa ekrandaki ayar yerine o kullanılır. Gerçek sunucularla henüz denenmedi.

## Testte veritabanından değer alma

**1. Salt okunur kullanıcı (veritabanı yöneticisi yapar).** SQL Server örneği (parolayı kendiniz belirleyin):
```sql
CREATE LOGIN ainan_okuyucu WITH PASSWORD = '<güçlü parola>';
USE kredi;
CREATE USER ainan_okuyucu FOR LOGIN ainan_okuyucu;
ALTER ROLE db_datareader ADD MEMBER ainan_okuyucu;
```
SQL kullanıcısıyla giriş için sunucuda "SQL Server ve Windows kimlik doğrulaması" (karışık mod) açık olmalıdır.
Kullanıcı seçilmezse SQL Server'a **sunucuyu çalıştıran Windows hesabıyla** bağlanılır; o hesabın yetkisi
geniş olabileceğinden salt okunur bir kullanıcı tercih edin.

**2. Ayarlar → Veritabanları** (yalnız yönetici): önce veritabanı kullanıcısı (parola şifreli saklanır, geri
okunmaz), sonra bağlantılar. Bağlantıyı hangi ekiplerin kullanacağı seçilir. **Dene** düğmesi bağlantıyı sınar.

**3. Testte:** "Veritabanından değer al" adımında bağlantı, `SELECT` sorgusu ve değişken adı yazılır; sonraki
adımların **değer** alanında `{{ad}}` kullanılır. Tutarlar için "Tutar eşit olmalı" ("1.692,67 TL" = 1692.67).

**Kurallar ve sınırlar**
- Tutarda yalnız eksi işareti ve parantez eksi sayılır; "(B)" gibi borç harfleri okunmaz. Tek ayraçtan sonra üç
  rakam binlik sayılır ("125,500" = 125500).
- Sorgu tek satır ve tek sütun döndürmelidir; yalnız `SELECT` / `WITH`. Asıl koruma kullanıcının yalnız okuma
  yetkisidir; program ayrıca yazma komutlarını reddeder ve her sorguyu geri alır.
- Sorgudan gelen değer koşum kaydına ve loglara yazılmaz. Ekranda zaten görünen değer ekran görüntüsünde kalabilir.
- Sorguyu merkez sunucu çalıştırır; uzak koşum makinesi veritabanına bağlanmaz.
- Desteklenen: SQL Server (ODBC Driver 17 veya 18) ve PostgreSQL. Oracle henüz yok.
- `tap run <dosya>` komut satırı koşumunda veritabanı adımı çalışmaz; testi ekrandan veya plandan koşun.

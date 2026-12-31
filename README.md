<p align="center"><img src="backend/app/api/static/logo.jpg" alt="Ainan" width="320"></p>

# Ainan — test otomasyon platformu

Web, Android ve iOS ekranları için test senaryosu yazma, koşma ve raporlama aracı. Kurum içinde (on-prem, internetsiz) çalışacak
şekilde tasarlandı. Terminal komutu: `tap`.

**Durum:** geliştirme aşamasında. Windows ve SQLite ile denendi; Linux, Docker, sunucu veritabanları ve gerçek
LDAP henüz denenmedi. Bağımsız güvenlik incelemesi yapılmadı.

## Özellikler
- Tıklayarak senaryo: uygulamada **Kayıt ile oluştur** (web tarayıcısı veya Android / iOS cihaz ekranı); komut satırından `tap record`
- Form ile veya YAML ile senaryo; tekrar kullanılan adım blokları, veri satırlarıyla koşum
- Adımlar: git, yaz, tıkla, listeden seç, tuşa bas, üzerine gel, dosya yükle; görünür / görünmez / metin / adres doğrulama, API yanıtı doğrulama; tarayıcı açmadan **API testi**
- Android ve iOS: Appium üzerinden gerçek cihaz veya emülatör; cihaz havuzu (cihaz başına tek test, boş cihaza otomatik yönlendirme); **Cihazlar** ekranından ekleme, durum ve bağlantı denemesi
- Testler ekranında işaretle → **Sete ekle ve koş**: set, plan ve koşum tek butonla
- Senaryo → set → plan; zamanlanmış koşum, ekran görüntülü sonuç, JUnit raporu
- Kalan adımda konsol ve ağ hataları; isteğe bağlı otomatik tekrar; kalan plan için Teams / e-posta bildirimi
- Ekipler: her ekip yalnız kendi kayıtlarını görür; testlerden seçerek set oluşturma, listede arama, set ve plan silme; aynı ad farklı ekiplerde kullanılabilir
- Denetim kanıt raporu: koşum veya toplu koşumdan "Raporu indir" (tek HTML dosyası; kim yazdı, onayladı, koştu; adımlar ve hata görüntüleri; PDF'e yazdırılabilir)
- Kararsız test karantinası (varsayılan kapalı, `quarantine_days`): süreli ve gerekçeli; karantinadaki test koşar ve raporda görünür ama pipeline'ı düşürmez
- Koşum durdurma ve iptal (tek koşum veya toplu koşumda kalanlar); süren test o anki adım bitince durur, temizlik adımları yine çalışır
- Kuru koşum: senaryo kaydedilmeden, hiçbir şey yazılıp tıklanmadan öğeler sayfada aranır; test verisi CSV dosyasından yüklenebilir
- Yapay zekâ taslağı: sayfada olmayan öğeyi kullanan taslak reddedilir; `tap eval` 20 cümlelik altın veri setiyle model kalitesini ölçer
- Yazısı resim olan (adı olmayan) butonlar da tanınır: seçiciyi kod üretir ve canlı sayfada görünürlüğünü doğrular. Görüntüden okuma **Entegrasyonlar > Yapay zekâ** ekranından açılır, varsayılan kapalıdır
- Test kullanıcısı havuzu (`accounts`): paralel koşumlar farklı kullanıcı alır; parolalar ortam değişkeninde kalır
- Onaylı iyileştirme: öğe bulunamayınca "Yeni hedef öner"; yapay zekâya yalnız maskeli öğe adları gider, öneri **Öneriler** sayfasında onaylanmadan hiçbir şey değişmez ve koşum sonucu etkilenmez
- Özellik paketleri (core / pro / enterprise): `disabled_features` ile kapatma ve imzalı lisans dosyası (`tap license`); kapalı özellik API'de 403 döner, menüde görünmez
- Sunucuda paralel koşum (`server_parallel`, varsayılan 1); uzak makinelerle daha da çoğaltılır
- Kalan koşumda "Hatayı açıkla": yapay zekâ olası neden ve çözüm önerir (yalnız istenince; sonucu değiştirmez)
- Gereksinim metninden birden fazla taslak senaryo; her biri doğrulanır ve yalnız siz kaydedince eklenir
- MCP sunucusu (`/api/mcp`): dış yapay zekâ asistanları pipeline anahtarıyla testleri listeler, plan başlatır, sonucu okur
- Ortam başına tarayıcı: Chrome/Edge, Firefox, Safari motoru (WebKit)
- "Görüntü aynı olmalı" adımı (referans görüntü, farklar kırmızı, yeni görünümü onaylama) ve "Erişilebilirlik" adımı (axe-core)
- İzleme için `/health`; Entegrasyonlar sayfasından Jira kaydı ve Teams bildirimi; sıkı kurum ayar örneği (`deploy/tap.regulated.yaml`); GitHub Actions ile otomatik test
- Genel bakış (QA çalışma masası, Material UI): kalan ve kararsız testler olası nedeniyle, tek tıkla plan / set koşturma, son koşumlar
- Raporlar: tek ekrana sığan duyarlı yerleşim; dönem / ortam / ekran süzgeci, önceki döneme göre değişim, koşum eğilimi, sonuç dağılımı, kalma nedenleri, yeni kalan / hâlâ kalan / düzelen testler, ekran kapsam haritası, gereksinim kapsamı, son koşumlar, en çok kalan / kararsız / en yavaş testler, makine durumu
- Uzak makinelerde paralel koşum; pipeline kapısı (tek senaryo kalırsa veya atlanırsa build başarısız)
- Ekip ayrımı, roller, LDAP / Active Directory girişi, çift onay, zincirli denetim kaydı
- SQLite, PostgreSQL, SQL Server, MySQL, Oracle için şema
- Cümleden test taslağı (Claude, Gemini veya OpenAI uyumlu yerel model). **Geçti/kaldı kararını yapay zekâ vermez.**

## Hızlı başlangıç (Windows, Python 3.12, Microsoft Edge)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.lock
Copy-Item .env.example .env
.\tap init
.\tap user yonetici --role admin
.\tap serve
# Sunucuyu yeniden başlatmak için: yeniden-baslat.cmd dosyasına çift tıklayın
```

`ornekleri-sil-baslat.cmd` yalnız `ornek` etiketli testleri, `hepsini-sil-baslat.cmd` bütün testleri siler (SIL yazılmadan silmez, önce `data/yedek` altına yedek alır), sonra sunucuyu başlatır.

Testler ekranında seçilen testler **Seçilenleri sil** ile silinebilir (Koşucu ve üstü; koşum geçmişi de silinir, denetim kaydı kalır). Tek isteğin gövdesi `max_request_mb` (varsayılan 2 MB; uzak makine adresleri en az 10 MB) ile sınırlıdır.

Tarayıcıda `http://127.0.0.1:8000`. Test edilecek adresler `config/tap.yaml` içindeki `allowed_hosts` listesine
yazılmalıdır; liste varsayılan olarak boştur.

Linux, internetsiz kurulum, HTTPS, servis, uzak makine ve yedekleme: [docs/KURULUM.md](docs/KURULUM.md).

## Senaryo örneği
```yaml
name: Login başarılı
steps:
  - action: goto
    url: "{{base_url}}"
  - action: fill
    target: {label: "Kullanıcı adı"}
    value: demo
  - action: click
    target: {role: button, name: "Giriş"}
  - action: assert_visible
    target: {text: "Hoş geldiniz"}
```

## Mobil senaryo örneği
```yaml
name: Mobil giriş
platform: android        # veya ios
steps:
  - action: fill
    target: {test_id: kullanici}
    value: demo
  - action: click
    target: {role: button, name: "Giriş"}
  - action: swipe
    value: up
  - action: assert_visible
    target: {text: "Hoş geldiniz"}
```
Cihaz kurulumu: [docs/KURULUM.md](docs/KURULUM.md#mobil-android-ve-ios). Henüz sahte Appium sunucusuyla denendi;
**gerçek cihaz veya emülatörle doğrulanmadı.**

## Komutlar
| Komut | İş |
|---|---|
| `tap record https://... --out t.yaml` | tarayıcıda yaparak senaryo oluştur |
| `tap run examples\login.yaml` | tek dosyayı koş (0 geçti, 1 kaldı, 2 hata) |
| `tap plan "gece" --junit r.xml` | planı koş, rapor yaz |
| `tap temizle --etiket ornek` / `--hepsi` | testleri sil (onay sorar, önce yedek alır) |
| `tap init` / `tap user <ad> --role admin` | veritabanını hazırla, kullanıcı ekle |
| `tap eval` / `tap cleanup` / `tap license` | taslak kalitesi ölçümü, eski görüntüleri silme, lisans |
| `tap backup <klasör>` / `tap restore <dosya>` | yedek alma ve geri yükleme |
| `tap agent --server https://... [--record]` | uzak koşum makinesi (`--record`: kayıt da bu bilgisayarda açılsın) |
| `tap ag` / `tap uzak-makine` | ağa açma hazırlığı ve uzak koşum makinesi (`aga-acik-baslat.cmd`, `uzak-makine-baslat.cmd`) |
| `tap db` / `tap ldap` / `tap plugins` | bağlantı ve ayar denetimi |
| `python -m pytest -q` | testler (`pip install pytest`) |

## Yapı
```
backend/app/domain | application                iş kuralları ve akışlar (dış bağımlılık yalnız pydantic ve yaml)
backend/app/adapters/                           persistence, access, running, connectors, assistant, ops
backend/app/api/                                REST uç noktaları (konu başına dosya); static: tarayıcıya giden dosyalar
backend/app/cli/                                tap komutları
frontend/src/                                   app, routes, pages, components, domain, lib (tek React uygulaması, Material UI); "npm ci && npm run build" api/static/desk.js üretir, sunucuda Node gerekmez
backend/tests/                                  unit, integration, ui, fixtures
config/  deploy/  docs/  plugins/  examples/     ayar, kurulum, belge, eklenti, örnek senaryo
```
Mimari kararlar ve tehdit modeli: [docs/adr.md](docs/adr.md) · Geliştirme kaydı: [step.log](step.log)

# Ainan — ürün ve arayüz tasarımı

Prototip: [ainan-prototip.html](ainan-prototip.html) (çift tıklayın; internet gerekmez). Veriler örnektir, hiçbir sisteme bağlanmaz. Üretim kodu değiştirilmedi.

## 0. Önceki 6 örneğin zayıflıkları

1. Beşi aynı iskelet: sol menü, 4 büyük sayı, grafik, "Son koşumlar" tablosu. Renk ve kart sırası değişiyor, iş akışı değişmiyor.
2. Tıklanınca hiçbir şey olmuyor: ayrıntı, hata inceleme, koşum başlatma yok.
3. Veriler tutarsız: ekran yüzdeleri, günlük sütunlar ve toplamlar birbirinden bağımsız uydurulmuştu.
4. "Kararsız", "geçme oranı", "kazanılan süre" gibi ölçülerin tanımı yoktu.
5. Yalnız özet ekranı vardı; test yazma, depo, plan, koşucu, entegrasyon yoktu.
6. "Uzay teması" ve "klasik" gibi seçenekler kullanıcı sorusu değil, görünüm tercihiydi. Ürünün kendine ait bir kimliği yoktu.

## 1. Bilgi mimarisi

| Grup | Ekran | Cevapladığı soru |
|---|---|---|
| İzle | Genel Bakış, Canlı Koşumlar, Koşum Ayrıntıları, Hata Analizi | Ne oluyor, ne kaldı, neden? |
| Tasarla | Test Deposu, Test Tasarlayıcı, Test Setleri, Koşum Planları | Ne test ediliyor, ne zaman? |
| Kalite | Kararsız Testler, Kapsam ve Risk, Sürüm Hazırlığı, Raporlar | Sonuca güvenebilir miyim, yayına çıkabilir miyiz? |
| Yönet | Koşucular ve Ortamlar, Entegrasyonlar, Ayarlar | Altyapı ve yetkiler |

İlke: özet → liste → çekmece (drawer) → tam inceleme. Gelişmiş ayrıntı istenince açılır.

**Sayım birimleri**
- **Test senaryosu:** depodaki tanım.
- **Koşum:** bir planın bir kez çalışması.
- **Test sonucu:** bir koşumda bir senaryonun nihai sonucu.
- **Deneme:** sonuç içindeki her çalıştırma (tekrarlar dahil).

**Ölçü tanımları**

| Ölçü | Tanım |
|---|---|
| Geçme oranı | (ilk denemede + tekrarda geçen) / çalıştırılan sonuç. Atlanan ve karantina hariç |
| İlk denemede başarı | tekrarsız geçen / çalıştırılan |
| Kararsız test | seçilen dönemde en az 3 kez yön değiştirmiş veya en az 2 kez tekrarda geçmiş |
| Kararsızlık skoru | (yön değişimi + tekrarda geçen) / koşum sayısı |
| Gereksinim kapsamı | otomatik testi olan gereksinim / tüm gereksinimler |
| Süreç riski | kritiklik (1–3) × (kapsanmayan % + 2 × kalma %) |
| Zaman kazancı | otomatik sonuç sayısı × elle test dakikası (kullanıcı değiştirir; tahmin) |

## 2. On dashboard konsepti

| | Konsept | Hedef kullanıcı | Ana akış | Yerleşim |
|---|---|---|---|---|
| A | Komuta Merkezi | Operasyon sorumlusu | Kuyruğu ve koşucuyu izle → tıkanmayı gör → hatayı aç | Canlı şerit + akış + altyapı |
| B | Kalite İçgörüleri | QA lideri | Ortak nedeni seç → kanıtı ve güveni oku → karar ver | Küme listesi + kanıt paneli |
| C | Koşum Alanı | Otomasyon mühendisi | Set seç → koş → log, ekran, adım izle | Üç bölme |
| D | Sürüm Hazırlığı | Test yöneticisi | Karar → kapılar → engelleyiciler | Karar şeridi + kapı tablosu |
| E | Kararsız Testler | Bakım sorumlusu | Öncelik sırası → geçmiş → karantina | Sıralı liste + ayrıntı |
| F | Kapsam ve Risk | Test analisti | Riskli süreç → gereksinim → boşluk → taslak | Risk tablosu + izlenebilirlik + uyumluluk |
| G | Benim Günüm | QA mühendisi | Gelen kutusu, klavyeyle (j, k, e) | E-posta benzeri |
| H | Yönetici Özeti | Mühendislik yönetimi | Tek cümle sonuç → dayanak → varsayım | Okunan rapor |
| I | Test Tasarlayıcı | Test yazarı | Adım ekle → düzenle → dene | Kütüphane + adımlar + özellik/önizleme |
| J | Hata Stüdyosu | Hata inceleyen | Kalan testi seç → zaman çizelgesi → karşılaştır → kayıt aç | Liste + kanıt + bağlam |

## 3. Yetenekler: kullanıcı değeri, yeri, aşaması

"Bugün" sütunu mevcut Ainan kodunu anlatır. "Denenmedi" = kod ve testi var, gerçek ortamda doğrulanmadı.

| Yetenek | Kullanıcı değeri | Arayüzde yeri | Bugün | Aşama |
|---|---|---|---|---|
| Web testi | Ana iş | Tasarlayıcı, Koşum Alanı | Var | MVP |
| API doğrulama | Ekransız, hızlı kontrol | Tasarlayıcı adımı | Var (tek istek adımı) | MVP |
| Mobil test | Aynı senaryo dili | Tasarlayıcı, Koşucular | Var, gerçek cihazda denenmedi | İleri |
| Kaydet ve oynat | Kodsuz başlangıç | Tasarlayıcı | Var | MVP |
| Adımla (low-code) yazım | QA geliştiriciye bağımlı olmaz | Tasarlayıcı | Var | MVP |
| Kodla test entegrasyonu | Mevcut testleri taşıma | Test Deposu | Yok (YAML ve eklenti var) | İleri |
| Doğal dilden taslak | Yazma süresini kısaltır | Tasarlayıcı | Var, gerçek modelle ölçülmedi | İleri |
| Veriyle koşum | Tek senaryo, çok durum | Tasarlayıcı | Var | MVP |
| Yeniden kullanılır blok | Bakım tek yerde | Adım kütüphanesi | Var | MVP |
| Ortam ve test verisi | Aynı test her ortamda | Ortamlar | Var (hesap havuzu); veri üretimi yok | MVP |
| Paralel koşum, koşucu havuzu | Süre kısalır | Komuta Merkezi, Koşucular | Var | MVP |
| Zamanlanmış koşum | Gece regresyonu | Koşum Planları | Var | MVP |
| Çoklu tarayıcı | Uyumluluk | Ortam ayarı, uyumluluk tablosu | Var | MVP |
| Ekran görüntüsü, log, ağ hataları | Kanıt | Hata Stüdyosu | Var | MVP |
| Video ve iz (trace) | Adımı geri izleme | Hata Stüdyosu | Yok (trace gizli bilgi saklayabilir; maskeleme gerekir) | İleri |
| Yalnız kalan adımı yeniden koşma | Hızlı deneme | Hata Stüdyosu | Yok (test baştan koşar) | İleri |
| Tekrar kuralı | Geçici hatayı ayırır | Koşum başlatma | Var | MVP |
| Onaylı self-healing önerisi | Bakım azalır, denetim kalır | Kalite İçgörüleri | Var | İleri |
| Sürüm geçmişi | Kim neyi değiştirdi | Test ayrıntısı | Var | MVP |
| Git, CI/CD | Yayın hattına bağlanır | Entegrasyonlar | CI/CD var; Git yok (senaryo YAML metni olarak görülür) | MVP |
| Jira, Azure DevOps | Hata kaydı | Hata Stüdyosu | Var, gerçek sunucuda denenmedi | MVP |
| Rol bazlı yetki, denetim kaydı | Banka şartı | Ayarlar | Var | MVP |
| Ayarlanabilir kalite kapısı | Nesnel yayın kararı | Sürüm Hazırlığı | Basit kapı var (kalan varsa başarısız); eşik ayarı yok | MVP |
| Hata kümeleme | 40 hata yerine 4 neden | Kalite İçgörüleri | Yok (tek koşum için neden etiketi ve açıklama var) | İleri |
| Kararsız test analizi | Güven | Kararsız Testler | Karantina var; skor ve geçmiş ekranı kısmi | MVP |
| Gereksinim izlenebilirliği | Boşluk görünür | Kapsam ve Risk | Temel kapsam var | İleri |
| Görsel ve erişilebilirlik denetimi | Ek hata türleri | Tasarlayıcı adımı | Var | MVP |
| MCP | Asistanla koşum | Entegrasyonlar | Var, gerçek istemciyle denenmedi | İleri |
| Değişikliğe göre test seçimi | Yalnız gerekeni koş | Koşum başlatma | Yok | Gelecek (AI) |
| Hata tahmini / risk skoru öğrenimi | Öncelik | Kapsam ve Risk | Yok | Gelecek (AI) |

## 4. Tasarım sistemi

**Marka.** İşaret: "A" biçiminde uyarlanan rota, teal eğri ve hedef düğümü. Yazı işareti küçük harf `ainan`, son "an" teal. Uygulama simgesi: indigo kare içinde işaret.

**Renkler** (açık / koyu)

| Belirteç | Açık | Koyu | Kullanım |
|---|---|---|---|
| brand | #4b45d6 | #8f8aff | Birincil eylem, seçim |
| nav | #0d8f86 | #3cc7bb | Marka vurgusu |
| pass | #1a7f37 | #4ac26b | Geçti |
| fail | #c4262e | #ff7078 | Kaldı |
| flaky | #9a6200 | #e0a83c | Kararsız, tekrarda geçti |
| run | #1f6feb | #6ca8ff | Koşuyor |
| quar | #7c4dbd | #b896f0 | Karantina |
| idle | #6b7386 | #8a92a8 | Sırada, boşta |
| bg / surface / line / ink | #f6f7f9 / #fff / #e3e6ec / #131722 | #0c0e14 / #13161f / #242a38 / #e8eaf2 | Zemin ve metin |

**Durum kuralı:** renk tek başına kullanılmaz; her durumda simge ve yazı vardır. Durum renkleri başka amaçla kullanılmaz.

**Yazı:** Segoe UI Variable / Inter / sistem; kimlik ve log için Cascadia Code. Başlık 19/650, bölüm 13/650, gövde 13, yardımcı 12.

**Aralık:** 4, 8, 12, 16, 24, 32. **Köşe:** 6 px. **Gölge:** yalnız çekmece ve pencerede.

**Bileşenler:** kabuk (daraltılabilir menü, üst çubuk), panel, ölçü şeridi, yapışkan başlıklı tablo, satır listesi, durum rozeti, geçmiş şeridi, ilerleme çubuğu, sekme, çekmece, pencere, komut paleti (Ctrl+K), ipucu, bildirim.

**Simgeler:** 24×24 ızgarada 1,7 px çizgi, prototip içinde gömülü (dış kütüphane yok).

**Erişilebilirlik:** klavye odağı görünür, tablo satırları Enter ile açılır, Esc kapatır, hareket azaltma tercihi desteklenir. Ekran okuyucuyla ve kontrast ölçüm aracıyla denetlenmedi.

## 5. Önerilen ana ekran

**Varsayılan açılış: G (Benim Günüm)** QA mühendisi için; **yönetici ve lider için D (Sürüm Hazırlığı)**; A ise duvar ekranı ve operasyon için.

Tek ekran seçilecekse **B + D birleşimi**: üstte yayın kararı, altında kalan testleri açıklayan ortak nedenler. Gerekçe: ekipler sabah "kaç test kaldı" değil "neden kaldı ve yayını engelliyor mu" diye sorar. Bu öneri kullanıcı testiyle doğrulanmadı.

## 6. MVP ve yol haritası

| Faz | İçerik | Ön koşul |
|---|---|---|
| 1 — Kabuk (MVP) | Yeni kabuk, marka, tema, komut paleti; mevcut Testler, Koşumlar, Koşum ayrıntısı ekranlarının yeni arayüze taşınması | React + MUI (Faz 15 kararı): Node.js ve paket onayı |
| 2 — Güven (MVP) | Benim Günüm, Hata Stüdyosu, Kararsız Testler | Sonuç geçmişini toplayan API'ler |
| 3 — Karar | Sürüm Hazırlığı (ayarlanabilir eşik), Kapsam ve Risk, Raporlar | Gereksinim kayıtlarının doldurulması |
| 4 — Zekâ | Hata kümeleme (önce kural tabanlı: aynı hata imzası), güven ve kanıt gösterimi | Gerçek koşum verisi; isabet ölçümü |
| 5 — İleri | Video/trace (maskeli), adımdan yeniden koşum, değişikliğe göre test seçimi | Güvenlik incelemesi |

Not: prototip saf HTML'dir; üretim arayüzü React + MUI olacaktır. Belirteçler MUI temasına taşınabilir.

## 7. Sıradan raporlama araçlarından ayıran özellikler

1. **Kanıtlı ve güven dereceli teşhis:** yapay zekâ tahmin olarak sunulur, geçti/kaldı ve yayın kararına karışmaz.
2. **Açıklanabilir yayın kararı:** her kapının ölçüsü, eşiği ve dayanağı görünür.
3. **Onaylı self-healing:** hiçbir senaryo kendiliğinden değişmez; her karar denetim kaydındadır.
4. **Boşluk dürüstlüğü:** "koşulmadı" başarı sayılmaz.
5. **Tamamen kurum içi:** internetsiz kurulum, yerel veya kurum onaylı model.
6. **Tek zincir:** gereksinim → senaryo → sonuç → hata kaydı.

## Doğrulama

Prototip Edge ile denendi: 10 konsept ve 14 ekran; 1440, 1024 ve 390 piksel genişlik; açık ve koyu tema; yatay taşma, betik hatası, düğmeler, filtreler, koşum simülasyonu ve toplamların tutarlılığı. Firefox ve Safari'de, gerçek telefonda ve kullanıcılarla denenmedi.

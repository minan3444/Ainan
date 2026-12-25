# Mimari kararlar (ADR) ve tehdit modeli
Tek dosya. Durum: Kabul (uygulandı) / Önerildi (ilgili fazda onaylanacak).

| No | Karar | Neden | Durum |
|---|---|---|---|
| 001 | Python 3.12, modüler monolit (ileride FastAPI) | Tek kişi için en az işletim yükü | Kabul |
| 002 | Playwright | Deterministik bekleme, ağ isteklerini denetleyebilme | Kabul |
| 003 | AI pass/fail kararı vermez | Tekrarlanabilirlik ve denetim | Kabul |
| 004 | Plugin: manifest + tap_sdk; regüle profilde imza ve konteyner izolasyonu | Aynı süreçteki Python kodu manifestle kısıtlanamaz | Önerildi (Faz 3) |
| 005 | Adres izin listesi test dosyasının dışında, varsayılan kapalı | Test yazarı iç ağa veya yabancı siteye erişememeli | Kabul (tarayıcı düzeyi) |
| 006 | Kullanıcı, proje ve audit alanları ilk DB şemasında | Sonradan eklemek veri taşıma gerektirir | Kabul (alanlar var; proje bazlı yetki yok) |
| 007 | Sır, ortama ve izinli adrese bağlıdır; çıktılar maskelenir, süreli saklanır | Sır ve müşteri verisi sızmasın | Kısmen (bağlama ve maskeleme var; saklama süresi yok) |
| 008 | Tarayıcı ayardan seçilir (şu an kurulu Edge) | İndirmesiz çalışma; kurum yönetimli tarayıcı | Kabul |
| 009 | JWT yerine sunucu taraflı oturum (HttpOnly, SameSite=Strict çerez) | Anında iptal; tarayıcıda okunamaz | Kabul |
| 010 | Dashboard bağımlılıksız HTML/CSS/JS (React ertelendi) | Kapalı ağ, CDN yok, küçük tedarik zinciri. Editör büyürse yeniden değerlendirilir | Kabul |
| 011 | Loglama: JSON satırları, run_id, otomatik maskeleme; denetim kaydı ayrı ve zincirli | SIEM uyumu; teknik log ile denetim izi karışmaz | Kabul |
| 012 | LLM: tek `complete` arayüzü; Claude resmi SDK, Gemini ve OpenAI uyumlu uçlar httpx | Sağlayıcı ayardan değişir; iş kodu SDK bilmez | Kabul |
| 013 | API anahtarı arayüzden girilir, veritabanında şifreli; istek yalnız `llm_allowed_urls` adreslerine; adres değişirse anahtar silinir | Anahtar geri okunamaz ve başka sunucuya gönderilemez | Kabul |
| 014 | AI yalnız taslak üretir; insan inceleyip kaydeder | 003 ile uyumlu | Kabul |
| 015 | LLM bağlantısı: işletim sistemi sertifika deposu + `llm_ca_file`, uzak adreste https zorunlu, yönlendirme izlenmez | Kurum iç sertifikaları; anahtar ağda açık veya başka sunucuya gitmez | Kabul |
| 016 | Set = kural (ekran/etiket) + elle seçim; Plan = setler + ortam; toplu koşum aynı kuyruğu kullanır | Yüzlerce senaryoda elle liste bakımı olmasın | Kabul |
| 017 | Uygulama veritabanı `.env` (DB_*) ile seçilir; uzak sunucuda TLS + sertifika doğrulama varsayılan | Kurum standardı ne ise o; parola kodda/git'te yok | Kabul |
| 018 | Taşınabilir şema: metinler Unicode, JSON metin olarak, mikrosaniyeli zaman; iş alma koşullu UPDATE; audit yazımı satır kilidiyle | Aynı davranış 5 veritabanında | Kabul |
| 019 | Senaryo formla veya YAML ile yazılır; adım bloğu koşum anında açılır; blok adı değişmez, blok içinde blok yok | YAML bilmeyen de yazar; tekrar tek yerden bakılır | Kabul |
| 020 | Kullanıcı silinmez, devre dışı bırakılır; yetki/parola değişince oturumlar kapanır | Denetim izi korunur | Kabul |
| 021 | Veri satırı = ayrı koşum; sütunlar {{ad}} değişkeni; sırlar satıra yazılmaz | Her veri için ayrı sonuç ve kanıt | Kabul |
| 022 | Zamanlama: plan başına gün + saat (sunucu saati), worker içinde; günde bir kez | Ek zamanlayıcı bağımlılığı yok, tek süreç | Kabul |
| 023 | Yedek bulucu deterministik; kayıtlı bilgi yalnız asıl hedefle geçen koşumdan güncellenir; iyileşen adım açıkça işaretlenir | Ekran değişince kırılmasın ama sessizce yanlış öğeye tıklamasın | Kabul |
| 024 | Çift onay ayarla açılır; onaylayan ≠ yazan; onaylanan hal (bloklar dahil) sabitlenir | Blok değiştirerek onayı atlatmak engellenir | Kabul |
| 025 | Saklama süresi yalnız ekran görüntülerini siler; koşum ve denetim kayıtları kalır | Kişisel veri azalır, iz korunur | Kabul |
| 026 | Ekip = proje; süzme ORM sorgu seviyesinde tek noktada; rol kullanıcı bazında, ekip üyelik ile; yönetici hepsini görür; blok/set/plan adları ekipler arası tekil | Unutulan bir uç noktadan sızıntı olmasın | Kabul |
| 028 | Uzak koşum: ajan HTTPS ile iş çeker; veritabanına erişmez, port açmaz; gizli değerler ve izinli adresler ajanın kendi ayarında; anahtarın yalnız özeti saklanır | Merkez ele geçse bile ajan izinsiz adrese gitmez, sır merkeze taşınmaz | Kabul |
| 029 | Ağa açmak yalnız TLS ile (`tap serve --host` sertifikasız reddedilir) | Parola ve anahtar açık gitmesin | Kabul |
| 030 | Mobil: Appium (W3C WebDriver) httpx ile doğrudan; istemci kütüphanesi yok. Cihaz yalnız koşan makinenin ayarında tanımlı; cihaz başına tek koşum; platform test dosyasında | Yeni bağımlılık yok; test yazan sunucu adresi seçemez; Android ve iOS aynı senaryo biçimi | Kabul |
| 031 | Uygulama içi kayıt: web kaydı sunucunun ekranında (yalnız yerel istek) veya `--record` ile izin veren ajanda; mobil kayıt cihaz ekran görüntüsüne tıklayarak, her adım koşum runner'ından geçer. Kayıtlar yalnız bellekte | Sunucu başka bilgisayarda pencere açamaz; yazılan değerler veritabanına girmez | Kabul |
| 032 | Cihazlar uygulamadan da eklenir (yalnız yönetici, denetim kaydına yazılır), ayar dosyasındakilerle birleşir; aynı https kuralı. Uzak ajan yalnız kendi ayarını kullanır | Dosya düzenlemeden cihaz havuzu; test yazan adres seçemez | Kabul |
| 033 | Yedek: SQLite'ın tutarlı kopyası + kanıtlar; ana anahtar varsayılan olarak hariç; sunucu veritabanları kendi araçlarıyla | Anahtar ile veri aynı dosyada durmasın | Kabul |
| 034 | Hata nedeni yalnız kural tabanlı "öneri"; sonucu etkilemez, saklanmaz. AI taslağında adsız `role` hedefi reddedilir | Karar insanda; adsız rol kararsız test üretiyor | Kabul |
| 027 | LDAP: ara-sonra-bağlan, yalnız ldaps, rol/ekip gruptan; yerel hesap öncelikli (acil erişim) | Kurum hesabı; dizin çökünce yönetici girebilsin | Kabul |

## Tehdit modeli (ilk sürüm)
| Tehdit | Önlem | Bugün | Kalan |
|---|---|---|---|
| Parola tahmini, CSRF, XSS | argon2, 5 hatada 15 dk kilit, özel başlık + SameSite, CSP, textContent | Var | IP bazlı hız sınırı yok; TLS için önüne ters vekil gerekir |
| SSRF / iç ağ erişimi | Adres izin listesi | Var | Yönlendirme (redirect) isteği yine gider; WebRTC kapsanmaz. Üretimde ağ düzeyinde çıkış kuralı şart |
| Yerel dosya okuma | file_roots sınırı | Var | Açılan yerel HTML'in iframe'i denetlenmez |
| Girilen değerin sızması | Loga yazılmaz; hata kırpılır; input'lar görüntüde maskelenir; sır yalnız bağlı sitede açılır | Var | Sayfanın düz metin gösterdiği veri maskelenmez; çıktı şifreleme ve saklama süresi yok |
| Bozuk veya kötü niyetli test dosyası | safe_load, sıkı şema, sabit eylem listesi | Var | Boyut sınırı yok |
| Yetkisiz kullanım, iz bırakmama | Kimlik, RBAC, zincirli audit, çift onay | Kimlik, rol, audit var | Çift onay, SSO, SIEM aktarımı, proje bazlı yetki |
| Kötü niyetli plugin | İmza, allowlist, izolasyon | Plugin yok | Faz 3 |
| Sayfa metniyle LLM yönlendirme | Sabit eylem listesi, goto yalnız base_url, istenmeyen sır reddi, insan onayı | Var | Kuru koşum yok; sayfa özeti buluta gitmeden maskelenmiyor |
| API anahtarı sızması | Şifreli saklama, yazılır ama okunmaz, log maskeleme, adres izin listesi | Var | Ana anahtar dosyada (kurumda TAP_MASTER_KEY / kasa) |
| Tedarik zinciri | Sürüm kilidi, SBOM, tarama, iç paket deposu | Yok | Faz 3'te CI ile |

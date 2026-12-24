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
| Sayfa metniyle LLM yönlendirme | Sabit eylem listesi, insan onayı, maskeleme | LLM yok | Faz 4–5 |
| Tedarik zinciri | Sürüm kilidi, SBOM, tarama, iç paket deposu | Yok | Faz 3'te CI ile |

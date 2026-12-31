"""Başarısız koşum için kural tabanlı "olası neden" önerisi.

Yalnız ipucudur: geçti / kaldı kararını değiştirmez, kararı insan verir.
"""
# Sıra önemli: ilk eşleşen kazanır.
RULES = (
    ("Site otomatik tarayıcıyı engelledi (robot denetimi)", ("robot denetimi",)),
    ("Test verisi veya ayar", ("tanımsız değişken", "sırrı", "sır ", "izin listesinde değil",
                               "izinli klasör", "dosya bulunamadı")),
    ("Ortam veya ağ", ("net::", "err_", "navigating to", "bağlanılamadı", "ulaşılamadı", "açılamadı",
                       "appium", "connection")),
    ("Seçici belirsiz", ("strict mode violation", "öğe eşleşti")),
    ("Beklenen sonuç farklı", ("to have url", "to contain text", "to be hidden", "beklenen durum",
                               "beklenen metin", "uyarı kutusu")),
    ("Öğe bulunamadı (arayüz değişmiş veya açılır pencere olabilir)",
     ("to be visible", "waiting for", "timeout")),
)


# Kullanıcının seçebileceği nedenler (kural listesi + kuralın üretemediği ikisi)
CAUSES = ("Uygulama hatası", *(name for name, _ in RULES), "Kararsız test")


def likely_cause(status: str, errors: list[str], tries: int = 1) -> str:
    if status == "passed":
        return "Kararsız test: ilk denemede kaldı, tekrarında geçti" if tries > 1 else ""
    if status not in ("failed", "error"):
        return ""
    text = " ".join(e for e in errors if e).lower()
    return next((name for name, signs in RULES if any(s in text for s in signs)), "Belirlenemedi")

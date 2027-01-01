"""Projeler sekmesi: sağ panelden ekleme, zorunlu alan, düzenleme, arama, silme."""
from playwright.sync_api import expect
from test_platform import app, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser


def test_projects_add_edit_search_and_delete(app):  # noqa: F811
    with signed_in_browser(app) as page:
        page.get_by_role("link", name="Projeler").click()
        add = page.get_by_role("button", name="Yeni proje", exact=True)
        save = page.get_by_role("button", name="Projeyi kaydet")
        name = page.get_by_label("Proje adı")
        expect(save).to_have_count(0)  # panel kendiliğinden açılmaz

        add.click()
        name.fill("   ")  # yalnız boşluk da boş sayılır
        save.click()
        expect(name).to_have_attribute("aria-invalid", "true")
        expect(page.get_by_text("Bu alan zorunludur.")).to_have_count(1)
        name.fill("Vazgeçilen")
        page.mouse.click(10, 400)  # panelin dışı: yazılan kaybolmaz
        page.wait_for_function("document.activeElement !== document.body")  # dışarı tıklayınca odak panele döner
        page.keyboard.press("Escape")  # yazı varken sorar
        question = page.get_by_role("dialog").filter(has_text="Kaydedilmemiş")
        question.get_by_role("button", name="Hayır").click()
        expect(name).to_have_value("Vazgeçilen")
        page.keyboard.press("Escape")
        question.get_by_role("button", name="Evet").click()
        expect(save).to_have_count(0)
        add.click()
        page.keyboard.press("Escape")  # boş panel sormadan kapanır
        expect(save).to_have_count(0)
        add.click()
        name.fill("Vazgeçilen")
        page.get_by_role("button", name="Vazgeç").click()
        expect(save).to_have_count(0)

        add.click()
        expect(name).to_have_value("")
        name.fill("Kredi")
        page.get_by_role("button", name="Ekran ekle").click()
        box = page.get_by_label("Ekran adı", exact=True)
        box.fill("Taksit")
        box.press("Enter")  # etikete dönüşür, form kaydedilmez
        expect(page.get_by_role("button", name="Taksit", exact=True)).to_be_visible()
        box.fill("Silinecek")
        box.press("Enter")
        page.get_by_role("button", name="Silinecek ekranını kaldır").click()
        page.get_by_role("button", name="Geri al").click()
        expect(page.get_by_role("heading", name="Ekranlar (2)")).to_be_visible()
        page.get_by_role("button", name="Silinecek ekranını kaldır").click()
        box.fill("taksit")
        box.press("Enter")
        expect(page.get_by_text("Bu ekran zaten ekli.")).to_be_visible()
        box.fill("")
        expect(page.get_by_role("combobox", name="Ekip")).to_be_disabled()  # sağ üstte seçili ekipten gelir
        expect(page.get_by_text("Sağ üstte seçili ekipten gelir.")).to_be_visible()
        name.press("Enter")  # Enter da kaydeder
        expect(save).to_have_count(0)
        expect(page.get_by_role("link", name="Kredi", exact=True)).to_be_visible()

        add.click()
        name.fill("Kredi")
        save.click()
        message = page.get_by_role("dialog").filter(has_text="zaten kullanılıyor")
        expect(message).to_be_visible()
        message.get_by_role("button", name="Tamam").click()
        expect(name).to_have_value("Kredi")  # hatada panel açık kalır
        page.get_by_role("button", name="Kapat").click()

        page.get_by_role("button", name="Düzenle").click()
        expect(page.get_by_role("heading", name="Projeyi düzenle: Kredi")).to_be_visible()
        expect(save).to_be_disabled()  # değişiklik yok
        expect(page.get_by_text("← Geri")).to_have_count(0)  # düzenleme paneli ayrı ekran değil
        page.get_by_role("button", name="Taksit", exact=True).click()  # etikete tıklayınca adı değişir
        page.get_by_label("Ekran 1", exact=True).fill("Taksit Hesabı")
        page.get_by_label("Ekran 1", exact=True).press("Enter")
        expect(save).to_be_enabled()
        name.fill("Bireysel Kredi")
        save.click()
        expect(save).to_have_count(0)
        expect(page.get_by_role("link", name="Bireysel Kredi")).to_be_visible()

        page.get_by_role("button", name="Düzenle").click()  # çok ekranda arama kutusu çıkar
        for number in range(1, 12):
            box.fill(f"Ekran {number:02d}")
            box.press("Enter")
        page.get_by_label("Eklenmiş ekranlarda ara").fill("11")
        expect(page.get_by_role("heading", name="Ekranlar (1 / 12)")).to_be_visible()
        save.click()
        expect(save).to_have_count(0)
        page.get_by_role("button", name="12 ekran").click()
        popup = page.get_by_role("dialog", name="Bireysel Kredi ekranları")
        popup.get_by_label("Ekran ara").fill("taksit")
        expect(popup.get_by_role("listitem")).to_have_count(1)
        page.keyboard.press("Escape")  # önce arama temizlenir
        expect(popup.get_by_role("listitem")).to_have_count(12)
        page.keyboard.press("Escape")
        expect(popup).to_have_count(0)

        page.get_by_label("Proje ara").fill("hesabı")  # ekran adıyla da bulunur
        expect(page.get_by_text("1 proje")).to_be_visible()  # sayaç süzülen sayıyı gösterir
        expect(page.locator("tbody tr")).to_have_count(1)
        page.get_by_label("Proje ara").fill("yok")
        expect(page.get_by_text("Proje bulunamadı.")).to_be_visible()
        page.get_by_label("Proje ara").fill("")

        page.get_by_role("button", name="Sil", exact=True).click()
        page.get_by_role("button", name="Evet").click()
        expect(page.get_by_text("Proje bulunamadı.")).to_be_visible()

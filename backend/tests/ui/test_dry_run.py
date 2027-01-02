"""Kuru koşum: öğeleri arar, hiçbir şeyi değiştirmez; CSV yükleme tarayıcıda denenir."""
import os
import re

from mui import choose
from playwright.sync_api import expect
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser


def test_dry_run_looks_but_does_not_touch(app):  # noqa: F811
    designer = client(app, "designer")
    reply = designer.post("/api/drafts/check", json={"source": SOURCE, "environment_id": 1})
    states = [s["state"] for s in reply.json()["steps"]]
    # goto, iki alan bulundu (yazılmadı), düğme bulundu (tıklanmadı), sonrası denenemez
    assert states == ["found", "found", "found", "found", "skipped"]
    assert "demo-only-pass" not in reply.text
    wrong = SOURCE.replace('name: "Giriş"}', 'name: "Yok"}')
    states = [s["state"] for s in designer.post("/api/drafts/check", json={
        "source": wrong, "environment_id": 1}).json()["steps"]]
    assert states[3] == "missing"
    assert client(app, "viewer").post("/api/drafts/check", json={"source": SOURCE, "environment_id": 1}).status_code == 403


def test_editor_dry_run_and_csv(app, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    test = admin.post("/api/tests", json={"source": SOURCE}).json()["id"]
    csv = tmp_path / "veri.csv"
    csv.write_text("kullanici,beklenen\ndemo,Merhaba\n", encoding="utf-8-sig")
    with signed_in_browser(app) as page:
        page.goto(page.url.split("#")[0] + f"#/tests/{test}")
        page.get_by_role("button", name="Dene", exact=True).click()
        expect(page.get_by_text("Denenemedi")).to_be_visible()
        page.get_by_role("tab", name="Test verisi").click()
        page.get_by_label("CSV dosyası").set_input_files(str(csv))
        expect(page.get_by_label("2. sütun adı")).to_have_value("beklenen")
        expect(page.get_by_label("1. satır 2. sütun")).to_have_value("Merhaba")


def test_shared_data_table_screen(app):  # noqa: F811
    with signed_in_browser(app) as page:
        page.get_by_role("link", name="Veri tabloları").click()
        page.get_by_role("button", name="Yeni tablo", exact=True).click()
        page.get_by_label("Tablo adı").fill("Kullanıcılar")
        page.get_by_label("1. sütun adı").click()
        # Excel'den yapıştırma: sekmeli metin, tıklanan kutudan başlayarak dolar
        page.get_by_label("1. sütun adı").evaluate(
            "(box) => { const data = new DataTransfer(); data.setData('text', 'kullanici\\ttoplam\\nayse\\t10\\n');"
            " box.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true})) }")
        expect(page.get_by_label("1. satır 2. sütun")).to_have_value("10")
        page.get_by_label("1. satır adı").fill("zengin müşteri")
        # veri hücresine yapıştırılan ";" yandaki hücreye taşmaz
        page.get_by_label("1. satır 1. sütun").evaluate(
            "(box) => { const data = new DataTransfer(); data.setData('text', 'a=1;b=2\\nc');"
            " box.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true})) }")
        expect(page.get_by_label("1. satır 1. sütun")).to_have_value("a=1;b=2")
        expect(page.get_by_label("1. satır 2. sütun")).to_have_value("10")
        page.get_by_role("button", name="2. satırı sil").click()
        page.get_by_label("1. satır 1. sütun").fill("ayse")
        page.get_by_role("button", name="Tabloyu kaydet").click()
        page.get_by_role("link", name="Kullanıcılar").click()
        expect(page.get_by_label("1. satır adı")).to_have_value("zengin müşteri")
        page.get_by_role("button", name="Vazgeç").click()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_role("tab", name="Test verisi").click()
        page.get_by_label("1. sütun adı").fill("kelime")  # satır yokken de başlık sekme değişince kalır
        page.get_by_role("tab", name="Adımlar").click()
        page.get_by_role("tab", name="Test verisi").click()
        expect(page.get_by_label("1. sütun adı")).to_have_value("kelime")
        choose(page.get_by_label("Veri kaynağı"), "Kullanıcılar")
        expect(page.get_by_label("1. satır 1. sütun")).to_have_value("ayse")
        if folder := os.environ.get("AINAN_EKRAN"):
            page.screenshot(path=f"{folder}/ortak-tablo.png")
        page.get_by_role("link", name="Veri tabloları").click()
        page.get_by_role("button", name="Evet").click()  # kaydedilmemiş yeni testten çıkılıyor
        page.get_by_role("link", name="Kullanıcılar").click()
        if folder := os.environ.get("AINAN_EKRAN"):
            page.screenshot(path=f"{folder}/veri-tablolari.png")
        page.get_by_role("button", name="Tabloyu sil").click()
        page.get_by_role("button", name="Evet").click()
        expect(page.get_by_text("Henüz tablo yok.")).to_be_visible()


def test_back_after_running_a_new_test_returns_to_the_saved_test(app):  # noqa: F811
    with signed_in_browser(app) as page:
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_label("Senaryo adı").fill("Geri dönüş")
        shown = page.get_by_label("Tarayıcıyı göster")  # Testler listesindeki ayarla aynı; test penceresiz koşar
        shown.check()
        assert page.evaluate("localStorage.getItem('showBrowser')") == "1"
        shown.uncheck()
        page.get_by_role("button", name="Çalıştır").click()
        expect(page).to_have_url(re.compile(r"#/(runs|batches)/\d+"))
        page.go_back()
        expect(page).to_have_url(re.compile(r"#/tests/\d+"))
        expect(page.get_by_label("Senaryo adı")).to_have_value("Geri dönüş")

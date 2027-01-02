"""QA çalışma masası (Material UI): kalan testler, hızlı başlatma, sığma ve güvenlik politikası."""
import re

import pytest
from mui import choose, chosen
from playwright.sync_api import expect
from test_recording_ui import (  # noqa: F401
    app,
    client,
    db,
    fake_record,
    signed_in_browser,
)


@pytest.mark.parametrize("width, height", [(1366, 700), (1920, 960)])
def test_desk_shows_quick_start_and_runs_a_set(app, width, height):  # noqa: F811
    admin = client(app, "admin")
    test_id = admin.post("/api/tests", json={"source": fake_record(None, "", "Masa testi", None)}).json()["id"]
    environment = admin.get("/api/environments").json()[0]["id"]
    admin.post("/api/suites", json={"name": "Duman", "test_ids": [test_id]})
    with signed_in_browser(app) as page:
        violations, errors = [], []
        page.on("console", lambda m: violations.append(m.text) if "Content Security Policy" in m.text else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_viewport_size({"width": width, "height": height})
        page.reload()
        page.get_by_role("link", name="Genel bakış").click()
        expect(page.get_by_role("heading", name="Bugün ilgilenmen gerekenler")).to_be_visible()
        expect(page.get_by_role("region", name="Kalan testler (0)")).to_be_visible()
        # Material stilleri uygulanmış olmalı (kart gölgesi), politika gevşetilmeden
        assert page.evaluate("() => getComputedStyle(document.querySelector('.desk section')).boxShadow") != "none"
        assert page.evaluate("() => { const m = document.querySelector('main');"
                             " return [m.scrollHeight - m.clientHeight, m.scrollWidth - m.clientWidth] }") == [0, 0]
        page.get_by_role("button", name="Çalıştır: Duman").click()
        expect(page).to_have_url(re.compile("#/batches/"))
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Menü").click()
        page.get_by_role("link", name="Genel bakış").click()
        expect(page.get_by_role("region", name="Son koşumlar")).to_be_visible()
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        assert not violations and not errors and environment


def test_history_filters_and_tabs(app):  # noqa: F811
    admin = client(app, "admin")
    test_id = admin.post("/api/tests", json={"source": fake_record(None, "", "Geçmiş testi", None)}).json()["id"]
    environment = admin.get("/api/environments").json()[0]["id"]
    admin.post("/api/runs", json={"test_id": test_id, "environment_id": environment})
    with signed_in_browser(app) as page:
        page.get_by_role("link", name="Koşum geçmişi").click()
        page.get_by_role("tab", name="Test koşumları").click()
        expect(page.get_by_role("link", name="Geçmiş testi")).to_be_visible()
        page.get_by_label("Koşumlarda test ara").fill("olmayan")
        expect(page.get_by_text("Bu süzgece uyan koşum yok.")).to_be_visible()
        expect(page.get_by_role("button", name="Sonraki sayfa")).to_have_count(0)  # tek sayfada sayfalama yok
        # yönetici koşumu onaylayarak siler
        page.get_by_label("Koşumlarda test ara").fill("")
        page.get_by_role("button", name=re.compile("Geçmiş testi koşumunu sil")).click()
        page.get_by_role("dialog").get_by_role("button", name="Evet").click()
        expect(page.get_by_text("Bu süzgece uyan koşum yok.")).to_be_visible()


def test_history_deletes_chosen_runs_together(app):  # noqa: F811
    admin = client(app, "admin")
    test_id = admin.post("/api/tests", json={"source": fake_record(None, "", "Toplu silme", None)}).json()["id"]
    environment = admin.get("/api/environments").json()[0]["id"]
    for _ in range(3):
        admin.post("/api/runs", json={"test_id": test_id, "environment_id": environment})
    with signed_in_browser(app) as page:
        page.get_by_role("link", name="Koşum geçmişi").click()
        page.get_by_role("tab", name="Test koşumları").click()
        boxes = page.get_by_role("checkbox", name=re.compile("^Seç: "))
        expect(boxes).to_have_count(3)
        boxes.first.check()
        page.get_by_role("button", name="Seçilenleri sil (1)").click()
        page.get_by_role("dialog").get_by_role("button", name="Evet").click()
        expect(boxes).to_have_count(2)
        page.get_by_role("checkbox", name="Tümünü seç").check()
        page.get_by_role("button", name="Seçilenleri sil (2)").click()
        page.get_by_role("dialog").get_by_role("button", name="Evet").click()
        expect(page.get_by_text("Bu süzgece uyan koşum yok.")).to_be_visible()


def test_new_step_types_can_be_written_in_the_form(app):  # noqa: F811
    with signed_in_browser(app) as page:
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        # yeni testte yalnız "sayfaya git" gelir; kutu {{base_url}} yerine ortamın ana sayfasını söyler
        address = page.get_by_label("Adres 1", exact=True)
        expect(address).to_have_value("")
        expect(address).to_have_attribute("placeholder", re.compile("^Ortamın ana sayfası"))
        expect(page.get_by_label("Eylem 2", exact=True)).to_have_count(0)
        page.get_by_role("button", name="+ Adım ekle").nth(1).click()
        choose(page.get_by_label("Eylem 2", exact=True), "switch_window")
        expect(page.get_by_label("Değer 2", exact=True)).to_have_value("new")
        choose(page.get_by_label("Eylem 2", exact=True), "assert_dialog")
        page.get_by_label("Değer 2", exact=True).fill("Parola girin")
        page.get_by_role("button", name="+ Adım ekle").nth(1).click()
        choose(page.get_by_label("Eylem 3", exact=True), "dialog_answer")
        expect(chosen(page.get_by_label("Cevap 3", exact=True))).to_have_value("accept")
        choose(page.get_by_label("Eylem 3", exact=True), "close_window")
        expect(page.get_by_label("Öğe 3", exact=True)).to_have_count(0)
        page.get_by_role("button", name="Diğer işlemler").click()
        page.get_by_role("menuitem", name="YAML görünümü").click()
        expect(page.get_by_role("textbox").last).to_contain_text("assert_dialog")
        assert not errors

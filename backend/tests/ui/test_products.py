"""Projeler (arayüz), liste süzgeçleri ve açılır pencere kapatma."""
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mui import choose, chosen
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import select
from test_dashboard import server  # noqa: F401
from test_platform import PASSWORD, SOURCE, app, client, db  # noqa: F401  (fixtures)

from app.adapters.ops.config import ROOT, load_config
from app.adapters.persistence import repository
from app.adapters.persistence.db import TestVersion
from app.adapters.running import execution, recorder, worker
from app.adapters.running.runners.web import WebRunner
from app.api import recording
from app.domain.model import Step, TestCase

HEADERS = {"X-Requested-With": "tap"}


def _client(app, role):  # noqa: F811
    client = TestClient(app, headers=HEADERS)
    assert client.post("/api/login", json={"username": role, "password": PASSWORD}).status_code == 200
    return client


def test_project_lifecycle_and_filters(app):  # noqa: F811
    designer, viewer = _client(app, "designer"), _client(app, "viewer")
    assert viewer.post("/api/projects", json={"name": "Mobil"}).status_code == 403
    project = designer.post("/api/projects", json={"name": "Mobil"}).json()["id"]
    assert designer.post("/api/projects", json={"name": "Mobil"}).status_code == 422
    source = SOURCE.replace("steps:", "screen: Giriş\nsteps:", 1)
    test = designer.post("/api/tests", json={"source": source, "project": "Mobil"}).json()["id"]
    assert designer.get(f"/api/tests/{test}").json()["project"] == "Mobil"
    # proje alanı gönderilmeyen kayıt bağlantıyı korur
    assert designer.put(f"/api/tests/{test}", json={"source": source}).status_code == 200
    assert viewer.get("/api/tests").json()[0]["project"] == "Mobil"
    designer.post("/api/suites", json={"name": "S", "test_ids": [test]})
    suite = viewer.get("/api/suites").json()[0]
    assert (suite["project_ids"], suite["screens"]) == ([project], ["Giriş"])
    environment = viewer.get("/api/environments").json()[0]["id"]
    designer.post("/api/plans", json={"name": "P", "environment_id": environment, "suite_ids": [suite["id"]]})
    assert viewer.get("/api/plans").json()[0]["project_ids"] == [project]
    assert designer.put(f"/api/projects/{project}", json={"name": "Mobil Şube"}).status_code == 200
    assert viewer.get("/api/projects").json() == [
        {"id": project, "team_id": 1, "name": "Mobil Şube", "tests": 1, "defined": ["Giriş"], "addresses": {},
         "screens": ["Giriş"]}]
    # silinen projenin testi kalır, bağlantısı kalkar
    assert designer.delete(f"/api/projects/{project}").status_code == 200
    assert viewer.get("/api/tests").json()[0]["project"] == ""


def test_close_popups_only_on_goto_and_web():
    with pytest.raises(ValueError, match="sayfaya git"):
        Step(action="back", close_popups=True)
    with pytest.raises(ValueError, match="açılır pencereyi kapatma"):
        TestCase(name="m", platform="android", steps=[
            {"action": "goto", "url": "app://x", "close_popups": True},
            {"action": "assert_visible", "target": {"text": "a"}}])


@pytest.mark.parametrize("close", [True, False])
def test_late_popup_is_closed_only_when_asked(tmp_path, close):
    page = (ROOT / "backend/tests/fixtures/popup.html").as_uri()
    config = replace(load_config(), timeout_ms=4000 if close else 1500)
    with WebRunner(config, tmp_path) as runner:
        opened = runner.execute(1, Step(action="goto", url=page, close_popups=close))
        if not close:
            runner.page.wait_for_timeout(700)
        clicked = runner.execute(2, Step(action="click", target={"role": "button", "name": "Devam et"}))
        assert opened.passed and clicked.passed is close
        assert runner.page.url == page  # "Hesap kapat" bağlantısına dokunulmadı


def test_sort_filter_and_popup_box_in_browser(server, db):  # noqa: F811
    with db.begin() as session:
        for name, project in (("Bravo", "Kart"), ("Alfa", "Kredi")):
            repository.save_test(session, SOURCE.replace("Login başarılı", name), "admin", project=project)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 1440, "height": 860})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").click()
        first = page.locator("tbody tr").first
        page.get_by_role("button", name=re.compile("^test", re.I)).click()
        expect(first).to_contain_text("Alfa")
        page.get_by_role("button", name=re.compile("^test", re.I)).click()
        expect(first).to_contain_text("Bravo")
        choose(page.get_by_label("Proje süzgeci"), label="Kredi")
        expect(page.get_by_text("1 / 2 test")).to_be_visible()
        page.get_by_role("link", name="Projeler").click()
        page.get_by_role("button", name="Yeni proje").click()
        page.get_by_role("button", name="Projeyi kaydet").click()  # boş gönderilen zorunlu alan kızarır
        expect(page.get_by_label("Proje adı")).to_have_attribute("aria-invalid", "true")
        page.get_by_label("Proje adı").fill("Döviz")
        expect(page.get_by_role("combobox", name="Ekip")).not_to_contain_text("Ekip seçin")
        for number, screen in enumerate(("Kur", "Çevirici"), 1):
            page.get_by_role("button", name="Ekran ekle").click()
            page.get_by_label("Ekran adı", exact=True).fill(screen)  # ikincisi Enter'sız: kaydedince yine girer
        page.get_by_role("button", name="Projeyi kaydet").click()
        page.get_by_role("button", name="2 ekran").click()  # listede sayı; tıklayınca alt alta
        expect(page.get_by_role("listitem").filter(has_text="Çevirici")).to_be_visible()
        expect(page.get_by_role("link", name="Döviz")).to_be_visible()  # liste yenilendi
        page.get_by_label("Proje ara").fill("döv")
        expect(page.locator("tbody tr")).to_have_count(1)
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        choice = page.get_by_label("Proje", exact=True)
        choose(choice, "Kart")
        choose(choice, "Döviz")  # seçiliyken de bütün projeler listede
        choose(choice, label="+ Yeni proje…")
        page.get_by_label("Yeni proje adı").fill("Sigorta")
        page.get_by_label("Açılır pencereyi kapat 1").check()
        page.get_by_role("button", name="Diğer işlemler").click()
        page.get_by_role("menuitem", name="YAML görünümü").click()
        expect(page.get_by_label("Test tanımı (YAML)")).to_have_value(re.compile("close_popups: true"))
        page.get_by_role("link", name="Setler").click()
        page.get_by_role("button", name="Evet").click()  # kaydedilmemiş yeni testten çıkılıyor
        # sayfa kaymaz, paneller kendi içinde kayar
        for link, button in (("Setler", "Yeni set"), ("Planlar", "Yeni plan"), ("Projeler", "Yeni proje")):
            page.get_by_role("link", name=link).click()
            # her sayfanın kendi butonu beklenir: ".split" eski sayfada da görünür, geç gelen çizim yazılanı silerdi
            expect(page.get_by_role("button", name=button)).to_be_visible()
            assert page.locator("main").evaluate("m => m.scrollHeight <= m.clientHeight + 1"), link
        page.get_by_role("link", name="Setler").click()
        for link, add, save_name, name_label in (("Setler", "Yeni set", "Seti kaydet", "Set adı"), ("Planlar", "Yeni plan", "Planı kaydet", "Plan adı")):
            page.get_by_role("link", name=link).click()
            page.get_by_role("button", name=add).click()
            page.get_by_role("button", name=save_name).click()  # boş gönderilen zorunlu alan kızarır, panel açık kalır
            expect(page.get_by_label(name_label)).to_have_attribute("aria-invalid", "true")
            page.get_by_role("button", name="Vazgeç").click()
        page.get_by_role("link", name="Ayarlar").click()
        page.get_by_role("link", name="Görünüm").click()
        page.get_by_label("Aydınlık tema").check()
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
        page.reload()
        expect(page.locator("html")).to_have_attribute("data-theme", "light")  # seçim saklanır
        page.get_by_role("link", name="Entegrasyonlar").click()
        expect(page.get_by_role("navigation", name="Entegrasyonlar bölümleri")).to_be_visible()
        page.get_by_role("button", name="Çıkış").click()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        assert not errors
        browser.close()


@pytest.mark.parametrize("show", [True, False])
def test_show_browser_choice_reaches_the_runner(app, db, tmp_path, monkeypatch, show):  # noqa: F811
    seen = []

    class Recorder:
        def __init__(self, *args, headless=True, team=0):
            seen.append(headless)
            raise RuntimeError("tarayıcı açılmadı")

    monkeypatch.setattr(execution, "WebRunner", Recorder)
    client = _client(app, "designer")
    test = client.post("/api/tests", json={"source": SOURCE}).json()["id"]
    environment = client.get("/api/environments").json()[0]["id"]
    body = {"test_id": test, "environment_id": environment, "show_browser": show}
    assert client.post("/api/runs", json=body).status_code == 202
    assert worker.run_one(db, load_config(), tmp_path / "art") is True
    assert seen == [not show]


@pytest.mark.skipif(not shutil.which("node"), reason="Node yok: arayüz kaynağı yalnız geliştirme makinesinde denenir")
def test_steps_are_shown_in_plain_words():
    cases = {"click role='button' name='Giriş'": "Tıkla: “Giriş” butonu",
             "fill label='Kullanıcı adı'": "Alana yaz: “Kullanıcı adı” alanı",
             "assert_visible text=\"Ali'nin hesabı\"": "Görünür olmalı: “Ali'nin hesabı” yazısı",
             "goto http://x.test/a?b=1": "Sayfaya git: http://x.test/a?b=1",
             "bilinmeyen şey": "bilinmeyen şey"}
    module = (ROOT / "frontend" / "src" / "domain" / "steps.js").as_uri()
    script = f"import {{ readableStep }} from '{module}'; console.log(JSON.stringify({json.dumps(list(cases))}.map(readableStep)))"
    out = subprocess.run([shutil.which("node"), "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", check=True)
    assert json.loads(out.stdout) == list(cases.values())


def test_run_from_the_test_page(server, db):  # noqa: F811
    with db.begin() as session:
        repository.save_test(session, SOURCE, "admin")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("link", name="Login başarılı").click()
        page.get_by_role("button", name="Çalıştır").click()
        expect(page).to_have_url(re.compile("#/runs/"))
        assert not errors
        browser.close()
    with db.begin() as session:
        assert session.scalars(select(TestVersion)).all().__len__() == 1  # değişiklik yoksa yeni sürüm yok


def test_run_button_stays_visible_on_a_narrow_screen(server, db):  # noqa: F811
    with db.begin() as session:
        repository.save_test(session, SOURCE.replace("Login başarılı", "Uzun " * 12), "admin")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 800, "height": 700})
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.goto(f"{server}/#/tests")
        expect(page.get_by_role("button", name="Çalıştır")).to_be_in_viewport(ratio=1)
        browser.close()


def test_selected_tests_run_from_the_list_in_one_step(server, db):  # noqa: F811
    with db.begin() as session:
        repository.save_test(session, SOURCE, "admin")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.goto(f"{server}/#/tests")
        page.get_by_label("Login başarılı seç").check()
        page.get_by_label("Yeni set adı").fill("Duman")
        page.get_by_role("button", name="Sete ekle ve koş").click()
        expect(page).to_have_url(re.compile("#/batches/"))
        expect(page.get_by_role("heading", name="Plan: Duman")).to_be_visible()
        # API testinde kuru koşum paneli görünmez
        page.goto(f"{server}/#/tests/new")
        expect(page.get_by_role("button", name="Dene", exact=True)).to_be_visible()
        choose(page.get_by_label("Tür", exact=True), "api")
        expect(page.get_by_role("button", name="Dene", exact=True)).to_be_hidden()
        assert not errors
        browser.close()


def test_type_tabs_separate_web_api_and_mobile(server, db):  # noqa: F811
    with db.begin() as session:
        repository.save_test(session, SOURCE, "admin")
        repository.save_test(session, "name: Servis\nplatform: api\nsteps:\n- action: assert_response\n  url: http://a/x\n", "admin")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        expect(page.get_by_role("link", name="Testler")).to_be_visible()  # giriş bitmeden adres değiştirme
        page.goto(f"{server}/#/tests")
        expect(page.get_by_role("tab", name="Tümü (2)")).to_have_attribute("aria-selected", "true")
        page.get_by_role("tab", name="API (1)").click()
        expect(page.get_by_role("link", name="Servis")).to_be_visible()
        expect(page.get_by_role("link", name="Login başarılı")).to_be_hidden()
        page.get_by_role("tab", name="Mobil (0)").click()
        expect(page.get_by_text("Test bulunamadı.")).to_be_visible()
        assert not errors
        browser.close()


def test_dark_theme_survives_reload_and_messages_are_popups(server, db):  # noqa: F811
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1400, "height": 800})
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Projeler").click()
        page.evaluate("localStorage.setItem('theme', 'dark')")
        page.reload()
        page.get_by_role("button", name="Yeni proje", exact=True).click()
        name = page.get_by_label("Proje adı")
        assert name.evaluate("e => getComputedStyle(e).color").startswith("rgb(255")  # yazı açık renk
        page.get_by_role("button", name="Vazgeç").click()
        page.get_by_role("button", name="Yeni proje", exact=True).click()
        name.fill("Döviz")
        page.get_by_role("button", name="Projeyi kaydet").click()
        expect(page.get_by_role("link", name="Döviz")).to_be_visible()
        page.screenshot(path=os.environ.get("SHOT", os.devnull), type="png")
        page.get_by_role("button", name="Yeni proje", exact=True).click()
        name.fill("Döviz")
        page.get_by_role("button", name="Projeyi kaydet").click()
        message = page.get_by_role("dialog")
        expect(message).to_contain_text("bu ad zaten kullanılıyor")
        expect(message).to_contain_text("Kontrol edin")
        message.get_by_role("button", name="Tamam").click()
        page.get_by_role("button", name="Vazgeç").click()  # hata varken panel açık kalır
        expect(page.get_by_role("dialog")).to_have_count(0)
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        expect(page.get_by_label("Ortam", exact=True)).to_have_count(1)  # tek ortam kutusu
        expect(page.get_by_label("Senaryo adı")).to_have_count(1)
        browser.close()


def test_long_lists_are_paged_and_searchable(server, app, db):  # noqa: F811
    admin = client(app, "admin")
    for number in range(30):
        source = SOURCE.replace("Login başarılı", f"Senaryo {number:02}")
        assert admin.post("/api/tests", json={"source": source}).status_code == 201
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1400, "height": 800})
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        # Testler: kendi süzgeçleri var; yalnız sayfalama eklendi
        page.get_by_role("link", name="Testler").click()
        rows = page.locator("tbody tr")
        expect(rows).to_have_count(25)
        page.get_by_role("button", name="Sonraki sayfa").click()
        expect(rows).to_have_count(5)
        page.get_by_label("Test ara").fill("Senaryo 07")  # süzgeç ilk sayfaya döndürür
        expect(rows).to_have_count(1)
        # ortak tablo (denetim kaydı): arama ve sayfalama birlikte
        page.get_by_role("link", name="Denetim kaydı").click()
        expect(rows).to_have_count(25)
        page.get_by_label("Tabloda ara").fill("böyle bir kayıt yok")
        expect(page.get_by_text("Aramaya uyan kayıt yok.")).to_be_visible()
        page.get_by_label("Tabloda ara").fill("")
        expect(rows).to_have_count(25)
        browser.close()


def test_project_address_is_saved_and_shown_on_the_test_page(server, db):  # noqa: F811
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 1440, "height": 860})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Projeler").click()
        page.get_by_role("button", name="Yeni proje", exact=True).click()
        page.get_by_label("Proje adı").fill("Kredi")
        page.get_by_role("button", name="Ekran ekle").click()
        page.get_by_label("Ekran adı", exact=True).fill("Taksit")
        page.get_by_role("button", name="Adres ekle").click()
        page.get_by_label("1. adres", exact=True).fill("https://kredi.ornek/")
        page.get_by_role("button", name="Projeyi kaydet").click()
        expect(page.get_by_role("cell", name="demo", exact=True)).to_be_visible()
        page.get_by_label("Proje ara").fill("taks")  # ekran adı da aranır
        expect(page.locator("tbody tr")).to_have_count(1)
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        # ekibin tek projesi ve tek ekranı hazır gelir
        expect(chosen(page.get_by_label("Proje", exact=True))).to_have_value("Kredi")
        expect(chosen(page.get_by_label("Ekran / modül"))).to_have_value("Taksit")
        expect(page.get_by_text("Koşulacak adres: https://kredi.ornek/")).to_be_visible()
        choose(page.get_by_label("Proje", exact=True), "")
        expect(page.get_by_text("(ortamın adresi)")).to_be_visible()
        assert not errors
        browser.close()


def test_leaving_an_unsaved_test_asks_first(server, db):  # noqa: F811
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 1440, "height": 860})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_role("link", name="Testler").click()  # dokunulmamış testte sorulmaz
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_role("button", name="Diğer işlemler").click()
        page.get_by_role("menuitem", name="YAML görünümü").click()
        expect(page.get_by_label("Test tanımı (YAML)")).to_be_visible()
        page.get_by_role("link", name="Testler").click()  # yalnız görünüm değişti: sorulmaz
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_label("Senaryo adı").fill("Yarım kalan")
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Hayır").click()
        expect(page.get_by_label("Senaryo adı")).to_have_value("Yarım kalan")
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Evet").click()
        expect(page.get_by_role("button", name="Yeni test")).to_be_visible()
        assert not errors
        browser.close()


def test_record_fill_adds_the_recorded_steps_in_the_editor(server, db, monkeypatch):  # noqa: F811
    def fake(config, url, name, work_dir):
        return recorder.to_yaml({"name": name, "steps": [{"action": "goto", "url": url},
                                                         {"action": "click", "target": {"role": "button", "name": "Kaydedilen"}}]})

    monkeypatch.setattr(recording, "record", fake)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 1440, "height": 860})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_role("button", name="+ Ortak adım ekle").first.click()  # ortak adım yokken açılır pencere
        expect(page.get_by_role("dialog")).to_contain_text("Henüz ortak adım yok")
        page.get_by_role("button", name="Tamam").click()
        page.get_by_role("button", name="Kayıt ile doldur").click()
        expect(chosen(page.get_by_label("Eylem 2"))).to_have_value("click")  # hazır adımların yerine geçer
        expect(page.get_by_label("Eylem 3")).to_have_count(0)
        page.get_by_role("button", name="Kayıt ile doldur").click()
        expect(chosen(page.get_by_label("Eylem 4"))).to_have_value("click")  # dolu testte sona eklenir
        monkeypatch.setattr(recording, "record", lambda *args: time.sleep(8) or fake(*args))
        page.get_by_role("button", name="Kayıt ile doldur").click()
        expect(page.get_by_role("button", name="Kaydet", exact=True)).to_be_disabled()
        page.get_by_role("link", name="Testler").click()  # süren kayıt varken sorulur
        page.get_by_role("button", name="Evet").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_role("button", name="Kayıt ile doldur").click()  # eski kayıt bırakıldı: yenisi başlar
        expect(page.get_by_text("Tarayıcı açıldı")).to_be_visible()
        page.get_by_role("button", name="Vazgeç").click()
        assert not errors
        browser.close()


def test_database_settings_and_query_step(server, db, tmp_path):  # noqa: F811
    shots = Path(os.environ.get("AINAN_EKRAN") or tmp_path)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.goto(f"{server}/#/settings/databases")
        page.get_by_role("button", name="1. Veritabanı kullanıcısı ekle").click()
        page.get_by_label("Kullanıcı tanım adı").fill("Test okuyucu")
        page.get_by_label("Veritabanı kullanıcı adı").fill("ro_user")
        page.get_by_label("Veritabanı parolası").fill("db-parolasi-123")
        page.screenshot(path=shots / "1-kullanici.png")
        page.get_by_role("button", name="Veritabanı kullanıcısı ekle", exact=True).click()
        expect(page.get_by_text("Veritabanı kullanıcısı kaydedildi")).to_be_visible()
        page.get_by_role("button", name="Tamam").click()
        page.get_by_role("button", name="2. Bağlantı ekle").click()
        page.get_by_label("Bağlantı adı").fill("Kredi Test")
        page.get_by_role("textbox", name="Sunucu", exact=True).fill("dbtest.kurum.local")
        page.get_by_role("textbox", name="Veritabanı", exact=True).fill("kredi")
        choose(page.get_by_label("Veritabanı kullanıcısı", exact=True), label="Test okuyucu")
        page.screenshot(path=shots / "2-baglanti.png")
        page.get_by_role("button", name="Bağlantı ekle", exact=True).click()
        expect(page.get_by_text("Bağlantı kaydedildi")).to_be_visible()
        page.get_by_role("button", name="Tamam").click()
        expect(page.get_by_role("cell", name="Kredi Test", exact=True)).to_be_visible()
        assert "db-parolasi-123" not in page.content()
        page.screenshot(path=shots / "3-liste.png", full_page=True)

        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        choose(page.get_by_label("Eylem 2"), "db_value")
        choose(page.get_by_label("Veritabanı 2"), "Kredi Test")
        page.get_by_label("Sorgu 2").fill("SELECT bakiye FROM hesap WHERE no = 1")
        page.get_by_label("Değişken adı 2").fill("bakiye")
        page.get_by_role("button", name="+ Adım ekle").nth(1).click()
        choose(page.get_by_label("Eylem 3"), "assert_number")
        choose(page.get_by_label("Öğe türü 3"), "css")
        page.get_by_label("Öğe 3").fill("#bakiye")
        page.get_by_label("Değer 3").fill("{{bakiye}}")
        page.screenshot(path=shots / "4-adimlar.png", full_page=True)
        page.get_by_role("button", name="Kaydet", exact=True).click()
        expect(page).to_have_url(re.compile(r"#/tests$"))
        page.get_by_role("link", name=re.compile("Yeni test")).first.click()
        expect(chosen(page.get_by_label("Veritabanı 2"))).to_have_value("Kredi Test")
        expect(page.get_by_label("Değişken adı 2")).to_have_value("bakiye")
        expect(page.get_by_label("Değer 3")).to_have_value("{{bakiye}}")
        page.set_viewport_size({"width": 390, "height": 844})  # telefon
        page.screenshot(path=shots / "5-telefon.png", full_page=True)
        assert not errors
        browser.close()

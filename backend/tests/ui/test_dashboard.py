"""Uçtan uca: gerçek sunucu + tarayıcı ile giriş, test kaydet, çalıştır, sonucu gör."""
import re
import time
import socket
import threading

import pytest
import uvicorn
from mui import choose, chosen
from playwright.sync_api import expect, sync_playwright
from test_platform import PASSWORD, SOURCE, db  # noqa: F401  (db fixture)

from app.adapters.access.vault import Vault
from app.adapters.assistant.llm import OpenAICompatible
from app.adapters.ops.config import load_config
from app.adapters.persistence import repository
from app.adapters.running.worker import work
from app.api.main import create_app


@pytest.fixture
def server(db, tmp_path):  # noqa: F811
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(create_app(db, tmp_path / "art", ["127.0.0.1"], load_config(),
                                                   Vault(tmp_path / "k")),
                                        port=port, log_level="error"))
    stop = threading.Event()
    threads = [threading.Thread(target=web.run),
               threading.Thread(target=work, args=(db, load_config(), tmp_path / "art", stop))]
    for thread in threads:
        thread.start()
    while not web.started:
        stop.wait(0.05)
    yield f"http://127.0.0.1:{port}"
    stop.set()
    web.should_exit = True
    for thread in threads:
        thread.join()


def test_user_journey(server, monkeypatch):
    draft = ('{"name": "AI taslağı", "steps": [{"action": "goto", "url": "{{base_url}}"},'
             ' {"action": "assert_visible", "target": {"role": "button", "name": "Giriş"}}]}')
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, system, user: time.sleep(3) or draft)
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Entegrasyonlar").click()
        choose(page.get_by_label("Sağlayıcı"), "openai_compatible")
        page.get_by_label("Model", exact=True).fill("yerel-model")
        page.get_by_role("button", name="Kaydet").click()
        expect(page.get_by_text("Kaydedildi")).to_be_visible()
        page.get_by_role("button", name="Tamam").click()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_role("button", name="Yapay zekâ ile doldur").click()
        expect(page.get_by_role("list", name="Yazım kuralları")).to_be_visible()
        page.get_by_role("button", name="Örnek ekle").click()
        expect(page.get_by_label("Ne test etmek istiyorsun?")).to_have_value(re.compile("Giriş butonuna tıkla"))
        page.get_by_label("Ne test etmek istiyorsun?").fill("Giriş butonu görünsün")
        page.get_by_role("button", name="Taslak üret").click()
        expect(page.get_by_role("list", name="Yapılanlar")).to_contain_text("Yapay zekâ adımları yazıyor", timeout=20000)
        expect(page.get_by_label("Senaryo adı")).to_have_value("AI taslağı", timeout=20000)
        page.get_by_role("button", name="Tamam").click()
        page.get_by_role("button", name="✨ Devamını üret").click()
        expect(page.get_by_text("gerçekten çalıştırılır")).to_be_visible()
        page.get_by_role("button", name="Kapat").click()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Evet").click()  # taslak kaydedilmedi
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_role("button", name="Diğer işlemler").click()
        page.get_by_role("menuitem", name="YAML görünümü").click()
        page.get_by_label("Test tanımı (YAML)").fill(
            SOURCE.replace("Login başarılı", "<img src=x onerror=alert(1)>"))
        page.get_by_role("button", name="Kaydet").click()
        page.get_by_role("button", name="Çalıştır").click()
        expect(page.locator(".head .badge")).to_have_text("Geçti", timeout=30_000)
        expect(page.locator(".steps li")).to_have_count(5)
        assert page.locator("main img").count() == 0  # test adı HTML olarak işlenmedi
        page.get_by_role("link", name="Setler").click()
        page.get_by_role("button", name="Yeni set", exact=True).click()
        page.get_by_label("Set adı").fill("Duman seti")
        page.locator(".checklist input").first.check()
        page.get_by_role("button", name="Seti kaydet").click()
        expect(page.get_by_role("link", name="Duman seti")).to_be_visible()
        page.get_by_role("link", name="Planlar").click()
        page.get_by_role("button", name="Yeni plan", exact=True).click()
        page.get_by_label("Plan adı").fill("Gece planı")
        page.locator(".checklist input").first.check()
        page.get_by_role("button", name="Planı kaydet").click()
        page.get_by_role("button", name="Planı çalıştır").click()
        expect(page.get_by_text("1 geçti")).to_be_visible(timeout=20000)
        # YAML bilmeden: blok yaz, form ile senaryo kur, çalıştır
        page.get_by_role("link", name="Ortak adımlar").click()
        page.get_by_role("button", name="Yeni blok", exact=True).click()
        page.get_by_label("Blok adı").fill("Sayfayı aç")
        page.get_by_role("button", name="+ Adım ekle").click()
        choose(page.get_by_label("Eylem 1"), "goto")
        page.get_by_role("button", name="Bloğu kaydet").click()
        expect(page.get_by_role("link", name="Sayfayı aç")).to_be_visible()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_label("Senaryo adı").fill("Formla yazıldı")
        choose(page.get_by_label("Ekran / modül"), label="+ Yeni ekran…")
        page.get_by_label("Yeni ekran adı").fill("Login")
        choose(page.get_by_label("Eylem 1"), "use")
        page.get_by_role("button", name="+ Adım ekle").nth(1).click()
        choose(page.get_by_label("Eylem 2"), "assert_visible")
        # adı listede olan roller ayrıca "Başka rol" yazdırmaz
        choose(page.get_by_label("Öğe türü 2"), "checkbox")
        expect(page.get_by_label("Öğe türü 2")).to_have_text("Onay kutusu")
        choose(page.get_by_label("Öğe türü 2"), "button")
        page.get_by_label("Öğe 2").fill("Giriş")
        # numarayı değiştirmek adımı o sıraya taşır; sınır dışı numara sona koyar
        page.get_by_label("1. adımın sırası").fill("9")
        page.get_by_label("1. adımın sırası").press("Enter")
        expect(chosen(page.get_by_label("Eylem 2"))).to_have_value("use")
        expect(page.get_by_label("Öğe 1")).to_have_value("Giriş")
        page.get_by_label("2. adımın sırası").fill("1")
        page.get_by_label("2. adımın sırası").press("Enter")
        expect(chosen(page.get_by_label("Eylem 1"))).to_have_value("use")
        # fareyle sürükle bırak: ikinci satır birincinin yerine, sonra geri
        for first in ("assert_visible", "use"):
            page.get_by_label("2. adımı sürükle").drag_to(page.get_by_label("1. adımı sürükle"))
            expect(chosen(page.get_by_label("Eylem 1"))).to_have_value(first)
        page.get_by_role("button", name="Kaydet").click()
        page.get_by_role("row", name=re.compile("Formla yazıldı")).get_by_role("button", name="Çalıştır").click()
        expect(page.locator(".head .badge")).to_have_text("Geçti", timeout=30_000)
        # veri satırları: iki koşum, tek grup; JUnit bağlantısı
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("link", name="Formla yazıldı").click()
        page.get_by_role("tab", name="Test verisi").click()
        for label, text in (("1. sütun adı", "dugme"), ("2. sütun adı", "not"), ("1. satır 1. sütun", "Giriş"),
                            ("1. satır 2. sütun", "a")):
            page.get_by_label(label).fill(text)
        page.get_by_role("button", name="+ Satır").click()
        page.get_by_label("2. satır 1. sütun").fill("Giriş")
        page.get_by_label("2. satır 2. sütun").fill("b")
        page.get_by_role("tab", name="Adımlar").click()
        page.get_by_label("Öğe 2").fill("{{dugme}}")
        page.get_by_role("button", name="Kaydet").click()
        page.get_by_role("row", name=re.compile("Formla yazıldı")).get_by_role("button", name="Çalıştır").click()
        expect(page.get_by_text("2 test · 2 geçti")).to_be_visible(timeout=30_000)
        expect(page.get_by_role("link", name="JUnit indir")).to_be_visible()
        page.get_by_role("link", name="Raporlar").click()
        expect(page.get_by_text("Başarı oranı")).to_be_visible()
        expect(page.locator("main")).not_to_contain_text("undefined")
        page.get_by_role("link", name="Ayarlar").click()
        page.get_by_role("button", name="Yeni ortam").click()
        page.get_by_label("Ortam adı").fill("ikinci")
        page.get_by_label("Başlangıç adresi").fill("https://uygulama.test")
        page.get_by_role("button", name="Ortam ekle").click()
        expect(page.get_by_role("row", name=re.compile("ikinci"))).to_contain_text("https://uygulama.test")
        page.get_by_role("link", name="Kullanıcılar").click()
        page.get_by_role("button", name="Yeni kullanıcı").click()
        page.get_by_label("Yeni kullanıcı adı").fill("yeni.kisi")
        page.get_by_label("İlk parola").fill(PASSWORD)
        page.get_by_role("button", name="Kullanıcı ekle").click()
        page.get_by_role("button", name="Tamam").click()
        expect(page.get_by_role("row", name=re.compile("yeni.kisi"))).to_contain_text("Tasarımcı")
        page.get_by_role("button", name="yeni.kisi düzenle").click()
        choose(page.get_by_label("Rol", exact=True), "runner")
        page.get_by_role("button", name="Kaydet", exact=True).click()
        page.get_by_role("button", name="Tamam").click()
        expect(page.get_by_role("row", name=re.compile("yeni.kisi"))).to_contain_text("Koşucu")
        # yöneticinin verdiği parola ilk girişte değiştirilir
        other = browser.new_page()
        other.goto(server)
        other.get_by_placeholder("Kullanıcı adı").fill("yeni.kisi")
        other.get_by_placeholder("Parola").fill(PASSWORD)
        other.get_by_role("button", name="Giriş yap").click()
        other.get_by_label("Mevcut parola").fill(PASSWORD)
        other.get_by_label("Yeni parola (en az 12 karakter)").fill(PASSWORD + "-yeni")
        other.get_by_label("Yeni parola (tekrar)").fill(PASSWORD + "-yeni")
        other.get_by_role("button", name="Kaydet ve devam et").click()
        expect(other.get_by_role("link", name="Testler")).to_be_visible()
        other.close()
        page.get_by_role("link", name="Raporlar").click()
        expect(page.locator(".card", has_text="Başarı oranı")).to_contain_text("%100")
        page.get_by_role("link", name="Denetim kaydı").click()
        expect(page.get_by_text("Zincir sağlam")).to_be_visible()
        browser.close()
    assert not errors


def test_second_person_approves_in_browser(server, db):  # noqa: F811
    db.configure(info={"four_eyes": True})
    with db.begin() as session:
        repository.save_test(session, SOURCE, "baska.kisi")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").click()
        expect(page.get_by_text("Onay bekliyor")).to_be_visible()
        page.get_by_role("table").get_by_role("link").first.click()
        page.get_by_role("button", name="Onayla").click()
        expect(page.get_by_role("button", name="Onayla")).to_have_count(0)
        expect(page.get_by_text("Onay bekliyor")).to_have_count(0)
        browser.close()


def test_team_picker_filters_in_browser(server, db):  # noqa: F811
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
        page.get_by_role("link", name="Ayarlar").click()
        page.get_by_role("link", name="Ekipler").click()
        page.get_by_role("button", name="Yeni ekip").click()
        page.get_by_label("Ekip adı").fill("Kredi")
        page.get_by_role("button", name="Ekip ekle").click()
        choose(page.get_by_label("Ekip", exact=True), label="Kredi")
        page.get_by_role("link", name="Testler").click()
        expect(page.get_by_text("0 / 0 test")).to_be_visible()
        choose(page.get_by_label("Ekip", exact=True), label="Tüm ekiplerim")
        page.get_by_role("link", name="Testler").click()
        expect(page.get_by_text("1 / 1 test")).to_be_visible()
        assert not errors
        browser.close()


def test_add_machine_and_pick_it_in_browser(server):  # noqa: F811
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Ayarlar").click()
        page.get_by_role("link", name="Koşum makineleri").click()
        page.get_by_role("button", name="Yeni makine veya pipeline anahtarı").click()
        page.get_by_label("Makine adı").fill("vm01")
        page.get_by_role("button", name="Anahtar oluştur").click()
        expect(page.locator("pre")).to_contain_text("TAP_AGENT_TOKEN=")
        page.get_by_role("link", name="Testler").click()
        expect(page.get_by_label("Tarayıcı", exact=True)).to_have_count(0)  # ayarlar kapalıyken üst çubuk sade
        page.get_by_role("button", name="Koşum ayarları").click()
        choose(page.get_by_label("Makine", exact=True), "vm01")
        choose(page.get_by_label("Tarayıcı", exact=True), "msedge")
        page.keyboard.press("Escape")
        expect(page.get_by_role("button", name="Koşum ayarları •")).to_be_visible()
        page.get_by_role("link", name="Test setleri").click()
        expect(page.get_by_label("Tarayıcı", exact=True)).to_be_visible()
        page.get_by_role("link", name="Planlar").click()
        expect(page.get_by_label("Makine", exact=True)).to_be_visible()
        assert not errors
        browser.close()

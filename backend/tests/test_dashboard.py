"""Uçtan uca: gerçek sunucu + tarayıcı ile giriş, test kaydet, çalıştır, sonucu gör."""
import re
import socket
import threading

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from app.adapters.files import load_config
from app.adapters.llm import OpenAICompatible
from app.adapters.vault import Vault
from app.adapters.worker import work
from app.api.main import create_app
from test_platform import PASSWORD, SOURCE, db  # noqa: F401  (db fixture)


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
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, system, user: draft)
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Ayarlar").click()
        page.get_by_label("Sağlayıcı").select_option("openai_compatible")
        page.get_by_label("Model", exact=True).fill("yerel-model")
        page.get_by_role("button", name="Kaydet").click()
        expect(page.get_by_text("Kaydedildi")).to_be_visible()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_label("Ne test etmek istiyorsun?").fill("Giriş düğmesi görünsün")
        page.get_by_role("button", name="Taslak üret").click()
        expect(page.get_by_label("Test tanımı (YAML)")).to_have_value(re.compile("AI taslağı"))
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_label("Test tanımı (YAML)").fill(
            SOURCE.replace("Login başarılı", "<img src=x onerror=alert(1)>"))
        page.get_by_role("button", name="Kaydet").click()
        page.get_by_role("button", name="Çalıştır").click()
        expect(page.locator(".head .badge")).to_have_text("Geçti", timeout=30_000)
        expect(page.locator(".steps li")).to_have_count(5)
        assert page.locator("main img").count() == 0  # test adı HTML olarak işlenmedi
        page.get_by_role("link", name="Setler").click()
        page.get_by_label("Set adı").fill("Duman seti")
        page.locator(".checklist input").first.check()
        page.get_by_role("button", name="Seti kaydet").click()
        expect(page.get_by_role("link", name="Duman seti")).to_be_visible()
        page.get_by_role("link", name="Planlar").click()
        page.get_by_label("Plan adı").fill("Gece planı")
        page.locator(".checklist input").first.check()
        page.get_by_role("button", name="Planı kaydet").click()
        page.get_by_role("button", name="Planı çalıştır").click()
        expect(page.get_by_text("1 geçti")).to_be_visible(timeout=20000)
        page.get_by_role("link", name="Genel bakış").click()
        expect(page.locator(".card", has_text="Başarı oranı")).to_contain_text("%100")
        page.get_by_role("link", name="Denetim kaydı").click()
        expect(page.get_by_text("Zincir sağlam")).to_be_visible()
        browser.close()
    assert not errors

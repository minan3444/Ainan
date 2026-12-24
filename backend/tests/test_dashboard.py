"""Uçtan uca: gerçek sunucu + tarayıcı ile giriş, test kaydet, çalıştır, sonucu gör."""
import socket
import threading

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from app.adapters.files import load_config
from app.adapters.worker import work
from app.api.main import create_app
from test_platform import PASSWORD, SOURCE, db  # noqa: F401  (db fixture)


@pytest.fixture
def server(db, tmp_path):  # noqa: F811
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(create_app(db, tmp_path / "art", ["127.0.0.1"]),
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


def test_user_journey(server):
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").click()
        page.get_by_role("button", name="Yeni test").click()
        page.get_by_label("Test tanımı (YAML)").fill(
            SOURCE.replace("Login başarılı", "<img src=x onerror=alert(1)>"))
        page.get_by_role("button", name="Kaydet").click()
        page.get_by_role("button", name="Çalıştır").click()
        expect(page.locator(".head .badge")).to_have_text("Geçti", timeout=30_000)
        expect(page.locator(".steps li")).to_have_count(5)
        assert page.locator("main img").count() == 0  # test adı HTML olarak işlenmedi
        page.get_by_role("link", name="Genel bakış").click()
        expect(page.locator(".card", has_text="Başarı oranı")).to_contain_text("%100")
        page.get_by_role("link", name="Denetim kaydı").click()
        expect(page.get_by_text("Zincir sağlam")).to_be_visible()
        browser.close()
    assert not errors

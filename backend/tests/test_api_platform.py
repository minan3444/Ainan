"""API testi: tarayıcı açmadan istek; yalnız izinli adres; yalnız API yanıtı adımı."""
import dataclasses
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import expect, sync_playwright

from app.adapters import execution, repository
from app.adapters.files import load_config
from app.domain.model import TestCase
from app.domain.policy import UrlPolicy
from test_dashboard import server  # noqa: F401
from test_platform import PASSWORD, app, db  # noqa: F401  (fixtures)


class Service(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"durum": "hazir"}')

    def log_message(self, *args):
        pass


@pytest.fixture
def service():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def source(url, extra=""):
    return f"name: Servis\nplatform: api\nsteps:\n- action: assert_response\n  url: {url}\n{extra}"


def run(text, hosts, tmp_path):
    config = dataclasses.replace(load_config(), policy=UrlPolicy(hosts, []), retries=0)
    results = []
    job = {"source": text, "variables": {}, "blocks": {}, "row": 0, "known": {}, "account": None}
    return execution.execute(job, config, tmp_path, results.append)[0], results


def test_api_test_runs_without_a_browser(service, tmp_path, monkeypatch):
    monkeypatch.setattr(execution, "WebRunner", None)  # tarayıcı açılmaya kalkarsa test düşer
    url = f"http://{service}/saglik"
    status, results = run(source(url, "  value: hazir\n"), [service], tmp_path)
    assert status == "passed" and results[0].description == f"assert_response GET {url}"
    status, results = run(source(url, "  status: 201\n"), [service], tmp_path)
    assert status == "failed" and results[0].error == "beklenen durum 201, gelen 200"
    status, results = run(source(url), [], tmp_path)
    assert status == "failed" and "izin listesinde değil" in results[0].error


def test_only_response_steps_are_accepted():
    with pytest.raises(ValueError, match="API senaryosunda"):
        TestCase(name="x", platform="api", steps=[{"action": "goto", "url": "http://a"},
                                                   {"action": "assert_response", "url": "http://a"}])


def test_web_worker_takes_api_runs(db):  # noqa: F811
    with db.begin() as session:
        test = repository.save_test(session, source("http://127.0.0.1:1/x"), "admin")
        assert test.platform == "api"
        repository.enqueue(session, test.id, 1, "admin")
        assert repository.claim_next(session, platforms=["web"]).platform == "api"


def test_api_test_can_be_written_on_screen(server):  # noqa: F811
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
        page.goto(f"{server}/#/tests/new")
        page.get_by_label("Senaryo adı").fill("Servis ayakta")
        page.locator("select:has(option[value=api])").select_option("api")
        expect(page.get_by_label("Eylem 1")).to_have_value("assert_response")
        assert page.get_by_label("Eylem 1").locator("option").count() == 1
        page.get_by_role("button", name="Kaydet").click()
        expect(page.get_by_role("link", name="Servis ayakta")).to_be_visible()
        assert not errors
        browser.close()

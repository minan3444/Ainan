"""API testi: tarayıcı açmadan istek; yalnız izinli adres; yalnız API yanıtı adımı."""
import dataclasses
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from mui import choose, chosen
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import select
from test_dashboard import server  # noqa: F401
from test_platform import PASSWORD, app, db  # noqa: F401  (fixtures)

from app.adapters.ops.config import load_config
from app.adapters.persistence import repository
from app.adapters.persistence.db import TestVersion
from app.adapters.running import execution
from app.domain.model import TestCase
from app.domain.policy import UrlPolicy
from app.domain.values import Secrets


class Service(BaseHTTPRequestHandler):
    seen: dict = {}

    def do_POST(self):
        Service.seen = {"auth": self.headers["Authorization"],
                        "body": self.rfile.read(int(self.headers["Content-Length"])).decode()}
        self.do_GET()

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


def run(text, hosts, tmp_path, secrets=None):
    config = dataclasses.replace(load_config(), policy=UrlPolicy(hosts, []), retries=0,
                                 secrets=secrets or Secrets({}, {}))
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


def test_api_test_can_be_written_on_screen(server, db):  # noqa: F811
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
        choose(page.get_by_label("Tür", exact=True), "api")
        expect(chosen(page.get_by_label("Eylem 1"))).to_have_value("assert_response")
        page.get_by_label("Eylem 1").click()
        expect(page.get_by_role("option")).to_have_count(1)
        page.keyboard.press("Escape")
        page.get_by_label("Başlıklar 1").fill("Authorization: Bearer {{secret:servis}}")
        page.get_by_role("button", name="Kaydet").click()
        expect(page.get_by_role("link", name="Servis ayakta")).to_be_visible()
        assert not errors
        browser.close()
    with db.begin() as session:
        saved = session.scalars(select(TestVersion)).one().source
    assert "Authorization: Bearer {{secret:servis}}" in saved


SECRET_STEP = ('  method: POST\n  headers:\n    Authorization: "Bearer {{secret:servis}}"\n'
               "  body: '{\"parola\": \"{{secret:parola}}\"}'\n")
VALUES = {"TAP_SECRET_SERVIS": "anahtar-degeri-123", "TAP_SECRET_PAROLA": 'gizli"parola'}


def test_secrets_reach_only_the_allowed_site(service, tmp_path):
    url = f"http://{service}/giris"
    bound = Secrets({"servis": [service], "parola": [service]}, VALUES)
    status, _ = run(source(url, SECRET_STEP), [service], tmp_path, bound)
    assert status == "passed"
    assert Service.seen == {"auth": "Bearer anahtar-degeri-123", "body": '{"parola": "gizli\\"parola"}'}

    Service.seen = {}
    elsewhere = Secrets({"servis": ["baska.example"], "parola": [service]}, VALUES)
    status, results = run(source(url, SECRET_STEP), [service], tmp_path, elsewhere)
    assert status == "failed" and "izin yok" in results[0].error and not Service.seen
    assert "anahtar-degeri" not in str(results)


def test_secrets_are_not_sent_without_encryption(tmp_path):
    bound = Secrets({"servis": ["servis.example"], "parola": ["servis.example"]}, VALUES)
    status, results = run(source("http://servis.example/x", SECRET_STEP), ["servis.example"], tmp_path, bound)
    assert status == "failed" and "https" in results[0].error


@pytest.mark.parametrize("step", [
    {"headers": {"Authorization": "Bearer elle-yazilan"}},
    {"headers": {"X-Api-Key": "elle"}},
    {"headers": {"Host": "baska"}},
    {"headers": {"X-Not": "a\nb"}},
    {"url": "http://a/?t={{secret:servis}}"},
])
def test_unsafe_requests_are_rejected_when_written(step):
    with pytest.raises(ValueError):
        TestCase(name="x", platform="api", steps=[{"action": "assert_response", "url": "http://a", **step}])

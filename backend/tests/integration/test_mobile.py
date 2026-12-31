"""Android / iOS: sahte Appium sunucusuyla runner, cihaz havuzu ve kuyruk yönlendirme.

Gerçek cihaz veya emülatör kullanılmaz; yalnız protokol ve akış sınanır.
"""
import dataclasses
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.adapters.running import devices
from app.adapters.persistence.db import Run
from app.adapters.ops.config import load_config
from app.adapters.ops.files import parse_test
from app.adapters.running.runners.mobile import ELEMENT, MobileRunner, locators
from app.adapters.running.worker import run_one
from app.domain.model import Step, Target, TestCase
from app.domain.values import Secrets
from test_platform import client, db, app  # noqa: F401  (fixtures)

MOBILE = """name: Mobil giriş
platform: android
steps:
  - {action: fill, target: {test_id: kullanici}, value: demo}
  - {action: click, target: {role: button, name: Giriş}}
  - {action: swipe, value: up}
  - {action: press, target: {test_id: kullanici}, value: Enter}
  - {action: click, target: {text: Kampanya}, optional: true}
  - {action: assert_hidden, target: {text: Yükleniyor}}
  - {action: assert_text, target: {test_id: mesaj}, value: Hoş geldiniz}
  - {action: back}
"""


class FakeAppium(BaseHTTPRequestHandler):
    calls: list = []
    package = "com.kurum.mobil"

    def reply(self, value, status=200):
        body = json.dumps({"value": value}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"] or 0)) or b"{}")
        self.calls.append((self.path, body))
        if self.path == "/session":
            return self.reply({"sessionId": "s1"})
        if self.path.endswith("/elements"):
            wanted = body["value"]
            if "Kampanya" in wanted or "Yükleniyor" in wanted:
                return self.reply([])
            count = 2 if "ikiz" in wanted else 1
            return self.reply([{ELEMENT: f"{wanted}#{i}"} for i in range(count)])
        self.reply(None)

    def do_GET(self):
        if self.path.endswith("/displayed"):
            return self.reply(True)
        if self.path.endswith("/text"):
            return self.reply("Hoş geldiniz demo")
        if self.path.endswith("/window/rect"):
            return self.reply({"width": 1080, "height": 2400})
        if self.path.endswith("/current_package"):
            return self.reply(self.package)
        self.reply({"error": "unknown"}, 404)

    def do_DELETE(self):
        self.calls.append((self.path, "delete"))
        self.reply(None)

    def log_message(self, *args):
        pass


@pytest.fixture
def appium():
    FakeAppium.calls, FakeAppium.package = [], "com.kurum.mobil"
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAppium)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join()
    server.server_close()


def phone(url, **extra):
    return devices.parse({"telefon": {"platform": "android", "server": url,
                                      "capabilities": {"appium:appPackage": "com.kurum.mobil"}, **extra}})


def config_with(url, **changes):
    return dataclasses.replace(load_config(), devices=phone(url), timeout_ms=1000, **changes)


def test_android_run_goes_to_a_device_and_ios_waits(app, db, tmp_path, appium):  # noqa: F811
    admin = client(app, "admin")
    test_id = admin.post("/api/tests", json={"source": MOBILE}).json()["id"]
    job = admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    assert not run_one(db, load_config(), tmp_path)  # cihazı olmayan makine mobil iş almaz
    assert run_one(db, config_with(appium), tmp_path)
    detail = admin.get(f"/api/runs/{job}").json()
    assert detail["status"] == "passed", detail
    session = dict(c for c in FakeAppium.calls if c[0] == "/session")["/session"]
    caps = session["capabilities"]["alwaysMatch"]
    assert caps["platformName"] == "Android" and caps["appium:automationName"] == "UiAutomator2"
    assert ("/session/s1", "delete") in FakeAppium.calls
    with db.begin() as s:
        assert s.get(Run, job).platform == "android"
    ios = admin.post("/api/tests", json={"source": MOBILE.replace("android", "ios").replace(
        "Mobil giriş", "iOS giriş")}).json()["id"]
    admin.post("/api/runs", json={"test_id": ios, "environment_id": 1})
    assert not run_one(db, config_with(appium), tmp_path)


def run_steps(url, tmp_path, *items, **config_changes):
    config = config_with(url, **config_changes)
    with devices.lease(config.devices, "android") as device:
        with MobileRunner(config, tmp_path, device) as runner:
            return [runner.execute(n, Step.model_validate(item)) for n, item in enumerate(items, 1)]


def test_ambiguous_target_fails_and_no_screenshot_by_default(tmp_path, appium):
    result, = run_steps(appium, tmp_path, {"action": "click", "target": {"test_id": "ikiz"}})
    assert not result.passed and "2 öğe eşleşti" in result.error and result.screenshot is None
    result, = run_steps(appium, tmp_path, {"action": "click", "target": {"test_id": "ikiz", "nth": 1}})
    assert result.passed


def test_secret_needs_the_bound_app_in_front(tmp_path, appium):
    secrets = Secrets({"parola": ["mobile/com.kurum.mobil"]}, {"TAP_SECRET_PAROLA": "cok-gizli-deger"})
    step = {"action": "fill", "target": {"test_id": "sifre"}, "value": "{{secret:parola}}"}
    ok, = run_steps(appium, tmp_path, step, secrets=secrets)
    assert ok.passed
    FakeAppium.package = "com.baska.uygulama"
    blocked, = run_steps(appium, tmp_path, step, secrets=secrets)
    assert not blocked.passed and "cok-gizli-deger" not in str(blocked)


def test_deep_link_outside_allow_list_is_blocked(tmp_path, appium):
    result, = run_steps(appium, tmp_path, {"action": "goto", "url": "https://kotu.example/"})
    assert not result.passed and "izin listesinde değil" in result.error


@pytest.mark.parametrize("step", ["{action: hover, target: {text: a}}", "{action: assert_url, value: a}",
                                  "{action: click, target: {css: a}}"])
def test_web_only_steps_are_rejected_for_mobile(step):
    with pytest.raises(ValueError, match="kullanılamaz"):
        parse_test(f"name: x\nplatform: ios\nsteps:\n  - {step}\n  - {{action: assert_visible, target: {{text: a}}}}\n", {})
    assert TestCase.model_validate({"name": "x", "steps": [{"action": "assert_url", "value": "a"}]})


def test_locator_text_is_escaped():
    attack = 'a") .resourceId("x'
    (_, value), = locators("android", Target(text=attack))
    assert value == 'new UiSelector().textContains("a\\") .resourceId(\\"x")'
    (_, value), = locators("ios", Target(text="a' OR 1==1"))
    assert "a\\' OR 1==1" in value


def test_pool_gives_each_device_to_one_run_and_validates_addresses():
    pool = phone("http://127.0.0.1:4723")
    with devices.lease(pool, "android"):
        assert devices.free_platforms(pool) == ["web"]
        with pytest.raises(LookupError, match="boş"):
            with devices.lease(pool, "android", wait=0.1):
                pass
    assert devices.free_platforms(pool) == ["web", "android"]
    with pytest.raises(ValueError, match="https"):
        phone("http://cihaz.kurum.local:4723")

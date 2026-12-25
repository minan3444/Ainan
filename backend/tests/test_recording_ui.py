"""Uygulama içinden kayıt: mobil (sahte Appium), web (ajan ve bu bilgisayar) ve yetkiler."""
import base64
import contextlib
import dataclasses
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from app.adapters import agent as agent_client, devices, recorder
from app.adapters.files import load_config, parse_test
from app.adapters.mobile_recorder import elements, target_at
from app.adapters.runners.mobile import ELEMENT, DriverError
from app.api import recording
from app.api.main import create_app
from test_mobile import FakeAppium, appium, phone  # noqa: F401  (fixtures)
from test_platform import PASSWORD, client, db, app  # noqa: F401  (fixtures)

XML = """<?xml version="1.0" encoding="UTF-8"?><hierarchy>
<android.widget.FrameLayout bounds="[0,0][1080,2400]">
<android.widget.EditText resource-id="com.x:id/user" bounds="[100,200][980,300]" text=""/>
<android.widget.EditText content-desc="sifre" password="true" bounds="[100,400][980,500]" text=""/>
<android.widget.Button text="Giriş" bounds="[100,600][980,700]"/>
<android.widget.Button text="Sil" bounds="[100,800][500,900]"/>
<android.widget.Button text="Sil" bounds="[600,800][980,900]"/>
</android.widget.FrameLayout></hierarchy>"""


def test_the_element_under_the_finger_becomes_the_target():
    items = elements(XML, "android")
    assert target_at(items, "android", 500, 250)[0] == {"test_id": "com.x:id/user"}
    assert target_at(items, "android", 500, 650)[0] == {"text": "Giriş"}
    assert target_at(items, "android", 700, 850)[0] == {"text": "Sil", "nth": 1}
    assert target_at(items, "android", 500, 450)[1].secure
    with pytest.raises(DriverError):
        target_at(items, "android", 5, 2000)
    with pytest.raises(DriverError):
        elements('<!DOCTYPE x [<!ENTITY a "b">]><x/>', "android")


class Screen(FakeAppium):
    def do_GET(self):
        if self.path.endswith("/source"):
            return self.reply(XML)
        if self.path.endswith("/screenshot"):
            png = Path(__file__).parents[1] / "app" / "api" / "static" / "mark.png"
            return self.reply(base64.b64encode(png.read_bytes()).decode())
        return super().do_GET()


@pytest.fixture
def device_app(app, db, tmp_path, monkeypatch):  # noqa: F811
    from http.server import ThreadingHTTPServer
    FakeAppium.calls, FakeAppium.package = [], "com.kurum.mobil"
    server = ThreadingHTTPServer(("127.0.0.1", 0), Screen)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    config = dataclasses.replace(load_config(), devices=phone(url), timeout_ms=1000)
    from app.adapters.vault import Vault
    built = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "master.key"))
    yield built, config
    built.state.recordings.close()
    server.shutdown()
    thread.join()
    server.server_close()


def test_clicking_on_the_device_screen_builds_a_runnable_scenario(device_app):
    built, config = device_app
    designer = client(built, "admin")
    assert designer.get("/api/record/options").json()["devices"][0]["free"]
    session = designer.post("/api/record/mobile", json={"device": "telefon", "environment_id": 1}).json()
    base = f"/api/record/mobile/{session['id']}"
    assert devices.free_platforms(config.devices) == ["web"]  # kayıt sürerken cihaz dolu
    assert designer.get(f"{base}/screen").headers["content-type"] == "image/png"
    act = lambda **body: designer.post(f"{base}/act", json=body)
    assert act(kind="type", x=0.5, y=0.104, value="demo").status_code == 200
    refused = act(kind="type", x=0.5, y=0.19, value="parola123")
    assert refused.status_code == 422 and "sır" in refused.json()["detail"]
    assert act(kind="tap", x=0.5, y=0.27).status_code == 200
    assert designer.post(f"{base}/finish", json={"name": "Mobil"}).status_code == 422  # doğrulama yok
    steps = act(kind="assert", x=0.5, y=0.27).json()["steps"]
    assert [s["action"] for s in steps] == ["fill", "click", "assert_visible"]
    done = designer.post(f"{base}/finish", json={"name": "Mobil"}).json()
    assert parse_test(done["source"], {}).platform == "android"
    assert devices.free_platforms(config.devices) == ["web", "android"]
    assert designer.get(f"{base}/screen").status_code == 404


def test_recordings_need_permission_and_belong_to_one_user(device_app):
    built, _ = device_app
    assert client(built, "viewer").get("/api/record/options").status_code == 403
    owner = client(built, "admin")
    session = owner.post("/api/record/mobile", json={"device": "telefon", "environment_id": 1}).json()
    other = client(built, "designer")
    assert other.get(f"/api/record/mobile/{session['id']}/screen").status_code == 404
    busy = other.post("/api/record/mobile", json={"device": "telefon", "environment_id": 1})
    assert busy.status_code == 409


def wait_done(api, key):
    for _ in range(100):
        job = api.get(f"/api/record/web/{key}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.1)
    raise AssertionError("kayıt bitmedi")


def fake_record(config, url, name, work_dir):
    return recorder.to_yaml({"name": name, "steps": [{"action": "goto", "url": url},
                                                     {"action": "assert_url", "value": "x"}]})


def test_web_recording_on_this_computer(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(recording, "record", fake_record)
    designer = client(app, "admin")
    assert designer.get("/api/record/options").json()["local"]
    body = {"url": "{{base_url}}", "environment_id": 1}
    key = designer.post("/api/record/web", json=body).json()["id"]
    job = wait_done(designer, key)
    assert job["status"] == "done" and job["case"]["steps"][0]["url"] == "{{base_url}}"
    remote = designer.post("/api/record/web", json=body, headers={"X-Forwarded-For": "10.0.0.5"})
    assert remote.status_code == 422
    outside = designer.post("/api/record/web", json={**body, "url": "https://baska.example/"})
    assert outside.status_code == 422


def test_web_recording_runs_on_the_chosen_agent_only_when_it_opted_in(app, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent_client, "record", fake_record)
    admin = client(app, "admin")
    token = admin.post("/api/agents", json={"name": "ayse-pc", "kind": "agent"}).json()["token"]
    agent_api = client(app, "admin")
    agent_api.headers.update({"Authorization": f"Bearer {token}"})
    body = {"url": "{{base_url}}", "environment_id": 1, "target": "ayse-pc"}
    agent_client.run_next(agent_api, load_config(), tmp_path)
    assert admin.post("/api/record/web", json=body).status_code == 422  # --record verilmedi
    agent_client.run_next(agent_api, load_config(), tmp_path, recording=True)
    assert admin.get("/api/record/options").json()["agents"] == ["ayse-pc"]
    key = admin.post("/api/record/web", json=body).json()["id"]
    assert admin.get(f"/api/record/web/{key}").json()["status"] == "waiting"
    agent_client.run_next(agent_api, load_config(), tmp_path, recording=True)
    assert admin.get(f"/api/record/web/{key}").json()["status"] == "done"


@contextlib.contextmanager
def signed_in_browser(built):
    """Uygulamayı gerçek bir sunucuda açar, admin ile giriş yapmış sayfayı verir."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    built.user_middleware[-1].kwargs["allowed_hosts"].append("127.0.0.1")
    server = uvicorn.Server(uvicorn.Config(built, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.05)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=load_config().browser_channel)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}")
            page.get_by_placeholder("Kullanıcı adı").fill("admin")
            page.get_by_placeholder("Parola").fill(PASSWORD)
            page.get_by_role("button", name="Giriş yap").click()
            page.get_by_role("link", name="Testler").click()
            page.get_by_role("button", name="Kayıt ile oluştur").click()
            yield page
            browser.close()
        assert errors == []
    finally:
        server.should_exit = True
        thread.join()


def save_in_editor(page, name):
    expect(page.get_by_label("Senaryo adı")).to_have_value(name, timeout=15000)
    page.get_by_role("button", name="Kaydet", exact=True).click()
    expect(page.get_by_role("link", name=name)).to_be_visible()


def test_web_record_button_opens_the_result_in_the_editor(app, monkeypatch):  # noqa: F811
    monkeypatch.setattr(recording, "record", fake_record)
    with signed_in_browser(app) as page:
        page.get_by_role("button", name="Tarayıcıyı aç ve kaydet").click()
        save_in_editor(page, "Kaydedilen senaryo")


def test_mobile_recording_screen_in_the_browser(device_app):
    with signed_in_browser(device_app[0]) as page:
        page.get_by_role("button", name="Cihazı bağla").click()
        screen = page.get_by_alt_text("Cihaz ekranı")
        expect(screen).to_be_visible()
        page.get_by_label("Ekrana tıklayınca").select_option("assert")
        box = screen.bounding_box()
        screen.click(position={"x": box["width"] * 0.5, "y": box["height"] * 0.27})
        expect(page.get_by_text("Görünür olmalı Giriş")).to_be_visible()
        page.get_by_role("button", name="Bitir ve düzenleyicide aç").click()
        save_in_editor(page, "Kaydedilen mobil senaryo")

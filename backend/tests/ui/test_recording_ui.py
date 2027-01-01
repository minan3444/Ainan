"""Uygulama içinden kayıt: mobil (sahte Appium), web (ajan ve bu bilgisayar) ve yetkiler."""
import base64
import contextlib
import dataclasses
import re
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from mui import choose, chosen
from playwright.sync_api import expect, sync_playwright
from test_mobile import MOBILE, FakeAppium, appium, phone  # noqa: F401  (fixtures)
from test_platform import PASSWORD, app, client, db  # noqa: F401  (fixtures)

from app.adapters.access.vault import Vault
from app.adapters.ops.config import load_config
from app.adapters.ops.files import parse_test
from app.adapters.persistence import inventory
from app.adapters.running import agent as agent_client
from app.adapters.running import devices, recorder
from app.adapters.running.mobile_recorder import elements, target_at
from app.adapters.running.runners.mobile import DriverError
from app.adapters.running.worker import run_one
from app.api import recording
from app.api.main import create_app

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
            png = Path(__file__).parents[2] / "app" / "api" / "static" / "mark.png"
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
    from app.adapters.access.vault import Vault
    built = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "master.key"))
    yield built, config
    built.state.recordings.close()
    server.shutdown()
    thread.join()
    server.server_close()


def test_clicking_on_the_device_screen_builds_a_runnable_scenario(device_app):
    built, config = device_app
    designer = client(built, "admin")
    assert designer.get("/api/record/options").json()["devices"][0]["state"] in ("ready", "offline")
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
    built.middleware_stack = None  # daha önce istek aldıysa yeni adres listesiyle yeniden kurulsun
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
            expect(page.get_by_role("button", name="Toplu taslak")).to_be_hidden()  # kayıt sayfası çizildi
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
        choose(page.get_by_label("Ekrana tıklayınca"), "assert")
        box = screen.bounding_box()
        screen.click(position={"x": box["width"] * 0.5, "y": box["height"] * 0.27})
        expect(page.get_by_text("Görünür olmalı Giriş")).to_be_visible()
        page.get_by_role("button", name="Bitir ve düzenleyicide aç").click()
        save_in_editor(page, "Kaydedilen mobil senaryo")


def test_admin_adds_a_device_in_the_app_and_runs_use_it(device_app, db, tmp_path):  # noqa: F811
    built, config = device_app
    url = config.devices[0].server
    admin, plain = client(built, "admin"), dataclasses.replace(config, devices=())
    body = {"name": "emu", "platform": "android", "server": url, "app": "com.kurum.mobil", "udid": "emulator-5554"}
    assert client(built, "designer").post("/api/devices", json=body).status_code == 403
    assert admin.post("/api/devices", json={**body, "server": "http://10.0.0.9:4723"}).status_code == 422
    assert admin.post("/api/devices", json={**body, "name": "telefon"}).status_code == 422  # ayar dosyasında var
    device_id = admin.post("/api/devices", json=body).json()["id"]
    listed = {d["name"]: d for d in admin.get("/api/devices").json()}
    assert listed["emu"]["udid"] == "emulator-5554" and listed["telefon"]["id"] is None
    assert [d.name for d in inventory.effective(db, plain).devices] == ["emu"]
    assert admin.post("/api/devices/emu/test").status_code == 200
    caps = [c for c in FakeAppium.calls if c[0] == "/session"][-1][1]["capabilities"]["alwaysMatch"]
    assert caps["appium:udid"] == "emulator-5554" and caps["appium:appPackage"] == "com.kurum.mobil"

    test_id = admin.post("/api/tests", json={"source": MOBILE}).json()["id"]
    job = admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    assert run_one(db, plain, tmp_path)  # yalnız uygulamadan eklenen cihazla koşar
    assert admin.get(f"/api/runs/{job}").json()["status"] == "passed"

    assert admin.put(f"/api/devices/{device_id}", json={**body, "active": False}).status_code == 200
    assert inventory.effective(db, plain).devices == ()
    assert admin.delete(f"/api/devices/{device_id}").status_code == 200
    assert [d["name"] for d in admin.get("/api/devices").json()] == ["telefon"]


def test_unreachable_device_is_shown_as_offline(app):  # noqa: F811
    admin = client(app, "admin")
    admin.post("/api/devices", json={"name": "yok", "platform": "ios", "server": "http://127.0.0.1:9"})
    assert admin.get("/api/devices").json()[0]["state"] == "offline"
    refused = admin.post("/api/devices/yok/test")
    assert refused.status_code == 422 and "ulaşılamadı" in refused.json()["detail"]


def test_devices_screen_in_the_browser(app):  # noqa: F811
    with signed_in_browser(app) as page:
        expect(page.get_by_text("Henüz cihaz yok.")).to_be_visible()  # kayıt ekranı
        expect(page.get_by_text("[object")).to_have_count(0)
        page.get_by_role("link", name="Cihazlar").click()
        expect(page.get_by_text("Henüz cihaz yok.")).to_be_visible()
        page.get_by_role("button", name="Yeni cihaz", exact=True).click()
        page.get_by_label("Cihaz adı").fill("Pixel emülatör")
        page.get_by_label("Appium adresi").fill("http://127.0.0.1:9")
        page.get_by_role("button", name="Cihazı kaydet").click()
        expect(page.get_by_role("cell", name="Pixel emülatör")).to_be_visible()
        page.get_by_role("link", name="Ayarlar").click()
        page.get_by_role("link", name="Koşum makineleri").click()
        page.get_by_role("button", name="Yeni makine veya pipeline anahtarı").click()
        page.get_by_label("Makine adı").fill("vm01")
        page.get_by_role("button", name="Anahtar oluştur").click()
        page.get_by_role("link", name="Cihazlar").click()
        page.get_by_role("link", name="Ayarlar").click()
        page.get_by_role("link", name="Koşum makineleri").click()
        expect(page.get_by_role("row", name="vm01").get_by_text("Kapalı")).to_be_visible()
        page.get_by_role("link", name="Cihazlar").click()
        expect(page.get_by_role("heading", name="Cihazlar")).to_be_visible()
        expect(page.get_by_text("Kapalı", exact=True)).to_be_visible()
        page.get_by_role("button", name="Düzenle").click()
        page.get_by_label("Etkin").uncheck()
        page.get_by_role("button", name="Cihazı kaydet").click()
        expect(page.get_by_text("Devre dışı", exact=True)).to_be_visible()
        page.get_by_role("button", name="Kaldır").click()
        page.get_by_role("dialog").get_by_role("button", name="Evet").click()
        expect(page.get_by_text("Henüz cihaz yok.")).to_be_visible()


def test_back_button_on_detail_screens(app):  # noqa: F811
    admin = client(app, "admin")
    test_id = admin.post("/api/tests", json={"source": fake_record(None, "", "Geri denemesi", None)}).json()["id"]
    with signed_in_browser(app) as page:  # kayıt ekranında açılır
        page.get_by_role("button", name="← Geri").click()
        expect(page.get_by_role("link", name="Geri denemesi")).to_be_visible()
        expect(page.get_by_role("button", name="← Geri")).to_have_count(0)  # liste ekranında yok
        page.get_by_role("link", name="Geri denemesi").click()
        page.get_by_role("button", name="← Geri").click()
        expect(page).to_have_url(re.compile(r"#/tests$"))
    assert test_id


@pytest.mark.parametrize("width, height", [(1536, 740), (1920, 960)])
def test_dashboard_fills_the_screen_without_scrolling(app, width, height):  # noqa: F811
    client(app, "admin").post("/api/tests", json={"source": fake_record(None, "", "Yerleşim", None)})
    with signed_in_browser(app) as page:
        page.set_viewport_size({"width": width, "height": height})
        page.get_by_role("link", name="Raporlar").click()
        page.locator(".dash").wait_for()
        expect(chosen(page.get_by_label("Dönem"))).to_have_value("14")  # kutu gösterilen verinin dönemini söyler
        main = page.evaluate("() => { const m = document.querySelector('main');"
                             " return [m.scrollHeight - m.clientHeight, m.scrollWidth - m.clientWidth,"
                             " document.documentElement.scrollHeight - innerHeight] }")
        assert main == [0, 0, 0]
        assert page.locator("main").bounding_box()["width"] > width - 240  # ekranı kaplar
        page.get_by_role("tab", name="En yavaş").click()
        expect(page.get_by_role("tab", name="En yavaş")).to_have_attribute("aria-selected", "true")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        expect(page.get_by_role("link", name="Testler")).to_be_visible()  # menü simgeye küçülür


def test_plan_form_opens_fully_on_a_phone(app):  # noqa: F811
    with signed_in_browser(app) as page:
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(page.url.split("#")[0] + "#/plans")
        page.get_by_role("button", name="Yeni plan").click()
        save = page.get_by_role("button", name="Planı kaydet")
        expect(save).to_be_in_viewport()  # panel ekrana sığar, kaydet düğmesi hep görünür
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="Vazgeç").click()
        page.evaluate("() => { const m = document.querySelector('main'); m.scrollTop = m.scrollHeight }")
        box = page.get_by_role("tab", name="Son toplu koşumlar").bounding_box()
        assert box["y"] + box["height"] <= 844


def test_team_builds_a_set_and_plan_from_its_own_tests(app):  # noqa: F811
    admin = client(app, "admin")
    for name in ("Kredi başvurusu", "Kredi hesaplama", "Kart limiti"):
        admin.post("/api/tests", json={"source": fake_record(None, "", name, None)})
    admin.post("/api/teams", json={"name": "Kredi"})
    with signed_in_browser(app) as page:
        page.get_by_role("link", name="Testler").click()
        expect(chosen(page.get_by_label("Ekip", exact=True))).to_have_value("2")  # adı ilk gelen ekip seçili
        expect(page.get_by_text("Henüz test yok.")).to_be_visible()      # öbür ekibinkiler görünmez
        choose(page.get_by_label("Ekip", exact=True), label="Varsayılan")
        expect(page.locator("th", has_text="Ekip")).to_have_count(0)
        expect(page.get_by_role("cell", name="Kart limiti", exact=True)).to_be_visible()  # yeni liste geldi
        page.get_by_label("Test ara").fill("kredi")
        page.get_by_label("Görünen testlerin hepsini seç").check()
        expect(page.get_by_text("2 seçili")).to_be_visible()
        page.get_by_label("Yeni set adı").fill("Regresyon")
        page.get_by_role("button", name="Seçilenlerden set oluştur").click()
        row = page.get_by_role("row", name="Regresyon")
        expect(row).to_contain_text("2")
        choose(page.get_by_label("Ekip", exact=True), label="Tüm ekiplerim")
        expect(page.locator("th", has_text="Ekip")).to_be_visible()
        row.get_by_role("button", name="Sil").click()
        page.get_by_role("dialog").get_by_role("button", name="Evet").click()
        expect(page.get_by_text("Henüz set yok.")).to_be_visible()
        # genel bakışta sağ üstten ekip seçimi: kenar menüyle aynı seçim
        page.get_by_role("link", name="Raporlar").click()
        tests_card = page.locator(".card", has_text="Test sayısı").locator("b")
        choose(page.get_by_label("Ekip", exact=True), label="Kredi")
        expect(tests_card).to_have_text("0")
        choose(page.get_by_label("Ekip", exact=True), label="Varsayılan")
        expect(tests_card).to_have_text("3")
        expect(chosen(page.get_by_label("Ekip", exact=True))).to_have_value("1")


def test_remember_me_and_admin_switch(app):  # noqa: F811
    with signed_in_browser(app) as page:
        def sign_out():
            page.get_by_role("button", name="Çıkış").click()
            page.get_by_role("button", name="Giriş yap").wait_for()

        page.evaluate("localStorage.setItem('menuPinned', '1')")  # Çıkış düğmesi açık menüde
        page.reload()
        sign_out()
        page.get_by_label("Beni hatırla").check()
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").wait_for()
        sign_out()
        expect(page.get_by_placeholder("Kullanıcı adı")).to_have_value("admin")
        expect(page.get_by_placeholder("Parola")).to_have_value("")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Testler").wait_for()
        page.goto(page.url.split("#")[0] + "#/settings/login")
        page.get_by_role("switch").or_(page.get_by_role("checkbox")).click()
        page.get_by_text("kapatıldı").wait_for()
        page.keyboard.press("Escape")
        sign_out()
        expect(page.get_by_label("Beni hatırla")).to_have_count(0)
        expect(page.get_by_placeholder("Kullanıcı adı")).to_have_value("")


def test_allowed_sites_add_edit_and_delete(db, tmp_path):  # noqa: F811
    config = dataclasses.replace(load_config(), allowlist_editable=True)  # yerel ayardan bağımsız
    with signed_in_browser(create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))) as page:
        page.goto(page.url.split("#")[0] + "#/settings/allowlist")
        page.get_by_role("button", name="Adres Ekle").click()
        save = page.get_by_role("button", name="Adres ekle", exact=True)
        save.click()  # iki zorunlu alan da boş
        address, kind = page.get_by_role("textbox", name="Adres", exact=True), page.get_by_role("combobox", name="Tür")
        expect(page.get_by_text("Adres zorunludur.")).to_be_visible()
        expect(page.get_by_text("Tür seçin.")).to_be_visible()
        expect(address).to_have_attribute("aria-invalid", "true")
        address.fill("*")
        kind.click()
        page.get_by_role("option", name="Test edilen site").click()
        save.click()
        expect(page.get_by_text("geçersiz adres")).to_be_visible()  # hata panelde, panel açık kalır
        address.fill("bir.kurum.local")
        page.get_by_label("Açıklama").fill("Kredi test ortamı")
        save.click()
        page.get_by_text("Adres eklendi").wait_for()
        page.keyboard.press("Escape")
        expect(page.get_by_role("cell", name="Kredi test ortamı")).to_be_visible()
        page.get_by_role("button", name="bir.kurum.local düzenle").click()
        address.fill("https://uc.kurum.local/x")
        page.get_by_role("button", name="Değişikliği kaydet").click()
        page.get_by_text("Adres güncellendi").wait_for()
        page.keyboard.press("Escape")
        expect(page.get_by_role("cell", name="uc.kurum.local", exact=True)).to_be_visible()
        page.get_by_role("button", name="uc.kurum.local sil").click()
        page.get_by_role("button", name="Evet").click()
        page.get_by_text("uc.kurum.local silindi").wait_for()
        page.keyboard.press("Escape")
        expect(page.get_by_role("cell", name="uc.kurum.local", exact=True)).to_have_count(0)

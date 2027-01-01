"""Entegrasyonlar: izin listesi, anahtarın şifreli saklanması, Teams bildirimi, Jira olayı ve ekran."""
import dataclasses
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from mui import chosen
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import select
from test_dashboard import server  # noqa: F401
from test_platform import PASSWORD, app, db  # noqa: F401  (fixtures)
from test_products import _client

from app.adapters.access.vault import Vault
from app.adapters.connectors import integrations, notify
from app.adapters.ops.config import load_config
from app.adapters.persistence.db import AuditEntry, Integration
from tap_sdk import Registry, RunFinished

HOSTS = ("jira.kurum.local", "127.0.0.1")


class Sink(BaseHTTPRequestHandler):
    received: list = []

    def _reply(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        self.received.append((self.path, self.headers.get("Authorization"), None))
        self._reply({"issues": []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.received.append((self.path, self.headers.get("Authorization"), body))
        self._reply({"key": "QA-1"})

    def log_message(self, *args):
        pass


@pytest.fixture
def sink():
    Sink.received = []
    web = ThreadingHTTPServer(("127.0.0.1", 0), Sink)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{web.server_port}"
    web.shutdown()


def test_only_allowed_https_hosts_and_secret_is_never_stored_plain(db, tmp_path):  # noqa: F811
    vault = Vault(tmp_path / "k")
    with db.begin() as session:
        for url in ("https://kotu.example", "http://jira.kurum.local", "https://a:b@jira.kurum.local"):
            with pytest.raises(ValueError):
                integrations.save(session, vault, HOSTS, "admin", "jira", url, "QA", "gizli-anahtar")
        with pytest.raises(ValueError, match="anahtar girilmedi"):
            integrations.save(session, vault, HOSTS, "admin", "jira", "https://jira.kurum.local", "QA", "")
        integrations.save(session, vault, HOSTS, "admin", "jira", "https://jira.kurum.local", "QA", "gizli-anahtar")
        integrations.save(session, vault, HOSTS, "admin", "jira", "https://jira.kurum.local", "KRD", "")  # anahtar korunur
    with db.begin() as session:
        row = session.get(Integration, "jira")
        assert row.project == "KRD" and "gizli" not in row.secret and vault.decrypt(row.secret) == "gizli-anahtar"
        assert "gizli" not in str(integrations.status(session))
        assert all("gizli" not in str(entry.detail) for entry in session.scalars(select(AuditEntry)))
        with pytest.raises(ValueError, match="anahtar girilmedi"):  # adres değişirse anahtar yeniden istenir
            integrations.save(session, vault, HOSTS, "admin", "jira", "http://127.0.0.1:1", "QA", "")


def test_saved_connections_are_used_when_runs_finish(db, tmp_path, sink):  # noqa: F811
    vault = Vault(tmp_path / "k")
    with db.begin() as session:
        integrations.save(session, vault, HOSTS, "admin", "jira", sink, "QA", "jira-anahtari")
        integrations.save(session, vault, HOSTS, "admin", "teams", "", "", f"{sink}/hook/gizli")
        assert integrations.status(session)["teams"]["url"] == "127.0.0.1"  # adresin kalanı gizli
    registry = Registry()
    config = dataclasses.replace(load_config(), integration_hosts=HOSTS, notify=None)
    config = integrations.connect_events(db, config, vault, registry)

    registry.run_listeners[0](RunFinished("r1", "Giriş", "failed", None))
    assert [path.split("?")[0] for path, _, _ in Sink.received] == ["/rest/api/2/search", "/rest/api/2/issue"]
    assert Sink.received[0][1] == "Bearer jira-anahtari"
    assert config.teams_webhook() == f"{sink}/hook/gizli"
    notify.send(config, "konu", "Ainan: 1 kaldı", teams=config.teams_webhook())
    assert Sink.received[-1][0] == "/hook/gizli" and Sink.received[-1][2] == {"text": "Ainan: 1 kaldı"}

    blocked = dataclasses.replace(config, integration_hosts=())  # izin kaldırılınca istek gitmez
    registry = Registry()
    integrations.connect_events(db, blocked, vault, registry)
    before = len(Sink.received)
    registry.run_listeners[0](RunFinished("r2", "Giriş", "failed", None))
    assert len(Sink.received) == before


def test_only_admin_manages_integrations(app):  # noqa: F811
    assert _client(app, "designer").get("/api/integrations").status_code == 403
    admin = _client(app, "admin")
    assert admin.get("/api/integrations").json()["jira"] is None
    refused = admin.put("/api/integrations/jira", json={"url": "https://kotu.example", "project": "QA", "secret": "x"})
    assert refused.status_code == 422 and "integration_hosts" in refused.json()["detail"]
    assert admin.put("/api/integrations/bilinmeyen", json={}).status_code == 404


def test_integration_cards_in_browser(server):  # noqa: F811
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 1440, "height": 860})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        page.get_by_role("link", name="Entegrasyonlar").click()
        page.get_by_role("link", name=re.compile("Gemini")).click()
        expect(chosen(page.get_by_label("Sağlayıcı"))).to_have_value("gemini")
        page.get_by_role("link", name="Proje yönetimi").click()
        expect(page.get_by_role("link", name=re.compile("Jira"))).to_contain_text("Tanımlı değil")
        page.get_by_label("Jira adresi").fill("https://kotu.example")
        page.get_by_label("Proje anahtarı").fill("QA")
        page.get_by_label("Erişim anahtarı").fill("deneme")
        page.get_by_role("button", name="Kaydet").click()
        expect(page.get_by_role("status")).to_contain_text("izinli değil")
        page.get_by_role("button", name="Tamam").click()
        page.get_by_role("link", name="Giriş").click()
        expect(page.locator("main")).not_to_contain_text("[object")
        expect(page.get_by_label("Arama kökü (base DN)")).to_be_visible()
        page.get_by_role("link", name="CI/CD").click()
        page.get_by_label("Anahtar adı").fill("azure-deneme")
        page.get_by_role("button", name="Anahtar oluştur").click()
        expect(page.locator("pre")).to_contain_text("TAP_PIPELINE_TOKEN=")
        assert not errors
        browser.close()

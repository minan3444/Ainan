"""Hata kanıtı (konsol / ağ), otomatik tekrar ve set bildirimleri."""
import dataclasses
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.adapters.connectors import notify, notify_settings
from app.adapters.persistence.db import Batch, Run
from app.adapters.running.execution import execute
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from app.domain.policy import UrlPolicy
from test_platform import client, db, app  # noqa: F401  (fixtures)

PAGE = """<meta charset="utf-8"><title>x</title><label>Ad <input id="ad"></label>
<button onclick="console.error('kayıt hatası ' + ad.value); fetch('/kirik?token=abc123')">Kaydet</button>"""


class Site(BaseHTTPRequestHandler):
    messages: list = []

    def do_GET(self):
        body = PAGE.encode() if self.path == "/" else b"yok"
        self.send_response(200 if self.path == "/" else 500)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.messages.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def site():
    Site.messages = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join()
    server.server_close()


def job(host, expected):
    source = f"""name: kanıt
steps:
  - {{action: goto, url: "http://{host}/"}}
  - {{action: fill, target: {{label: Ad}}, value: gizli-musteri-adi}}
  - {{action: click, target: {{role: button, name: Kaydet}}}}
  - {{action: assert_visible, target: {{text: {expected}}}}}
"""
    return {"source": source, "variables": {}, "blocks": {}, "row": 0, "known": {}}


def config_for(host, **changes):
    return dataclasses.replace(load_config(), policy=UrlPolicy([host], []), timeout_ms=1500, **changes)


def test_failed_step_carries_console_and_network_errors_without_values(tmp_path, site):
    seen = []
    status, _, _, tries = execute(job(site, "Kaydedildi"), config_for(site), tmp_path, seen.append)
    assert (status, tries) == ("failed", 1)
    evidence = seen[-1].evidence
    assert "konsol: kayıt hatası ***" in evidence and f"istek 500: GET http://{site}/kirik" in evidence
    assert "gizli-musteri-adi" not in evidence and "abc123" not in evidence
    assert all(step.evidence is None for step in seen[:-1])


def test_failed_test_is_retried_but_error_free_pass_is_not(tmp_path, site):
    seen = []
    status, _, _, tries = execute(job(site, "yok-boyle"), config_for(site, retries=2), tmp_path, seen.append)
    assert (status, tries) == ("failed", 3) and len(seen) == 12
    status, _, _, tries = execute(job(site, "Kaydet"), config_for(site, retries=2), tmp_path, seen.append)
    assert (status, tries) == ("passed", 1)


def plan_of(admin, *names):
    ids = [admin.post("/api/tests", json={"source":
           f"name: {name}\nsteps:\n  - {{action: goto, url: '{{{{base_url}}}}'}}\n"
           f"  - {{action: assert_visible, target: {{text: {name}}}}}\n"}).json()["id"] for name in names]
    suite = admin.post("/api/suites", json={"name": "s", "test_ids": ids}).json()["id"]
    plan = admin.post("/api/plans", json={"name": "gece", "suite_ids": [suite], "environment_id": 1})
    return plan.json()["id"]


def test_batch_with_failures_notifies_once_with_names_only(app, db, tmp_path, site, monkeypatch):  # noqa: F811
    monkeypatch.setenv("TAP_NOTIFY_WEBHOOK", f"http://{site}/hook")
    config = dataclasses.replace(load_config(), timeout_ms=1500,
                                 notify=notify_settings.NotifySettings(webhook=True))
    admin = client(app, "admin")
    batch = admin.post(f"/api/plans/{plan_of(admin, 'Kullanıcı', 'Olmayan')}/runs").json()["id"]
    assert run_one(db, config, tmp_path) and not Site.messages  # grup henüz bitmedi
    assert run_one(db, config, tmp_path)
    message, = Site.messages
    assert "Plan: gece" in message["text"] and "1 kaldı" in message["text"] and "✗ Olmayan" in message["text"]
    assert "Kullanıcı" not in message["text"]
    notify.batch_finished(db, config, batch)
    assert len(Site.messages) == 1
    with db.begin() as s:
        assert s.get(Batch, batch).notified_at and {r.tries for r in s.query(Run)} == {1}


def test_notify_settings_are_checked():
    assert notify_settings.parse({}) is None
    with pytest.raises(ValueError, match="sender"):
        notify_settings.parse({"smtp": {"host": "mail.kurum.local"}})
    with pytest.raises(ValueError, match="starttls"):
        notify_settings.parse({"smtp": {"host": "m", "sender": "a@b", "to": ["c@d"], "user": "u",
                                        "starttls": False}})


def test_api_response_is_checked_within_the_allow_list(tmp_path, site):
    def run(extra, url=None):
        seen = []
        source = f"name: api\nsteps:\n  - {{action: assert_response, url: \"{url or f'http://{site}/'}\"{extra}}}\n"
        status = execute({"source": source, "variables": {}, "blocks": {}, "row": 0, "known": {}},
                         config_for(site), tmp_path, seen.append)[0]
        return status, seen[0].error

    assert run(", value: Kaydet") == ("passed", None)
    assert run(', method: POST, body: \'{"a": 1}\'')[0] == "passed"
    assert "gelen 500" in run("", f"http://{site}/yok")[1]
    assert run(", status: 500", f"http://{site}/yok")[0] == "passed"
    assert run(", value: boyle-bir-metin-yok")[1] == "yanıtta beklenen metin yok"
    assert "izin listesinde değil" in run("", "http://baska.example/")[1]

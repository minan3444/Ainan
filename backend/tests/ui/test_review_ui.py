"""Gerçek tarayıcıda: öneri isteme, onaylama ve kalma nedenini düzeltme (model taklit edilir)."""
from dataclasses import replace

from mui import choose, chosen
from playwright.sync_api import expect
from test_platform import SOURCE, client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser

from app.adapters.access.vault import Vault
from app.adapters.assistant.llm import OpenAICompatible
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from app.api.main import create_app


def test_suggest_approve_and_correct_cause(db, tmp_path, monkeypatch):  # noqa: F811
    config = replace(load_config(), timeout_ms=1500, healing=False)
    app = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))
    admin = client(app, "admin")
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    reply = '{"target":{"role":"button","name":"Giriş"},"confidence":90,"reason":"adı farklı"}'
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, s, u: reply)
    broken = SOURCE.replace('name: "Giriş"}', 'name: "Devam"}')
    test = admin.post("/api/tests", json={"source": broken}).json()["id"]
    job = admin.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]
    while run_one(db, config, tmp_path / "art"):
        pass
    with signed_in_browser(app) as page:
        page.goto(page.url.split("#")[0] + f"#/runs/{job}")
        choose(page.get_by_label("Kalma nedeni"), "Uygulama hatası")
        expect(page.get_by_text("Neden:", exact=True)).to_be_visible()
        expect(chosen(page.get_by_label("Kalma nedeni"))).to_have_value("Uygulama hatası")
        page.get_by_role("button", name="Yeni hedef öner (yapay zekâ)").click()
        expect(page.get_by_role("row", name="Devam")).to_contain_text("%90")
        page.get_by_role("button", name="Onayla").click()
        expect(page.get_by_text("Onaylandı")).to_be_visible()
    assert admin.get(f"/api/tests/{test}").json()["version"] == 2
    detail = admin.get(f"/api/runs/{job}").json()
    assert detail["cause"] == "Uygulama hatası" and detail["cause_by_user"] and detail["status"] == "failed"
    assert client(app, "viewer").put(f"/api/runs/{job}/cause", json={"cause": ""}).status_code == 403
    assert admin.put(f"/api/runs/{job}/cause", json={"cause": "uydurma"}).status_code == 422

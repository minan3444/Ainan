"""Hata açıklaması: maskeli bilgi gider, sonuç değişmez, yetkisiz rol isteyemez (model taklit edilir)."""
from dataclasses import replace

from playwright.sync_api import expect

from app.adapters.persistence.db import AiDecision
from app.adapters.ops.config import load_config
from app.adapters.assistant.llm import OpenAICompatible
from app.adapters.access.vault import Vault
from app.adapters.running.worker import run_one
from app.api.main import create_app
from app.application.explain import facts
from test_platform import SOURCE, client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser


def test_query_strings_are_not_sent():
    text = facts("Ortam", [(False, "goto https://a.local/x?token=abc123", "istek 500: https://a.local/y#k=9", None)], None)
    assert "abc123" not in text and "k=9" not in text and "https://a.local/x" in text


def test_failed_run_is_explained_without_changing_it(db, tmp_path, monkeypatch):  # noqa: F811
    config = replace(load_config(), timeout_ms=1500, healing=False)
    app = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))
    admin = client(app, "admin")
    test = admin.post("/api/tests", json={"source": SOURCE.replace("Hoş geldiniz", "Yok")}).json()["id"]
    job = admin.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]
    while run_one(db, config, tmp_path / "art"):
        pass
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    asked = []
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, s, u: asked.append(u) or
                        '{"explanation": "Beklenen yazı görünmedi.", "suggestion": "Metni kontrol edin."}')
    url = f"/api/runs/{job}/explanation"
    assert client(app, "viewer").post(url).status_code == 403
    assert admin.post(url).json()["suggestion"] == "Metni kontrol edin."
    assert "KALDI" in asked[0] and "demo-only-pass" not in asked[0]
    assert admin.get(f"/api/runs/{job}").json()["status"] == "failed"
    with db.begin() as session:
        saved = session.query(AiDecision).one()
        assert (saved.kind, saved.outcome) == ("explain", "explained")
    with signed_in_browser(app) as page:
        page.goto(page.url.split("#")[0] + f"#/runs/{job}")
        page.get_by_role("button", name="Hatayı açıkla").click()
        expect(page.get_by_text("Beklenen yazı görünmedi.")).to_be_visible()

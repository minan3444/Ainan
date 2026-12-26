"""Gereksinim metninden taslaklar: doğrulanır, kaydedilmez, kullanıcı tek tek kaydeder (model taklit)."""
from dataclasses import replace

from playwright.sync_api import expect

from app.adapters.ops.files import load_config
from app.adapters.assistant.llm import OpenAICompatible
from app.adapters.access.vault import Vault
from app.api.main import create_app
from app.application.generate import SPLIT, split_requirements
from test_platform import client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser

GOOD = ('{"name": "Giriş", "steps": [{"action": "goto", "url": "{{base_url}}"}, '
        '{"action": "assert_visible", "target": {"label": "Şifre"}}]}')


def fake(self, system, request):
    if system == SPLIT:
        return '{"scenarios": ["Şifre alanını gör", "Olmayan düğmeye bas"]}'
    if "Olmayan" in request:
        return ('{"name": "x", "steps": [{"action": "click", "target": {"text": "Yok"}}, '
                '{"action": "assert_visible", "target": {"label": "Şifre"}}]}')
    return GOOD


def test_split_is_limited():
    many = '{"scenarios": [' + ", ".join(f'"s{i}"' for i in range(20)) + "]}"
    assert len(split_requirements(lambda s, u: many, "metin")) == 8


def test_drafts_are_checked_and_saved_only_on_request(db, tmp_path, monkeypatch):  # noqa: F811
    app = create_app(db, tmp_path / "art", ["testserver"], replace(load_config()), Vault(tmp_path / "k"))
    admin = client(app, "admin")
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    monkeypatch.setattr(OpenAICompatible, "complete", fake)
    body = {"text": "Giriş ekranında şifre alanı görünmelidir.", "environment_id": 1}
    assert client(app, "viewer").post("/api/drafts/scenarios", json=body).status_code == 403
    drafts = admin.post("/api/drafts/scenarios", json=body).json()["drafts"]
    assert "source" in drafts[0] and "sayfada olmayan" in drafts[1]["error"]
    assert admin.get("/api/tests").json() == []  # hiçbir şey kendiliğinden kaydedilmez
    with signed_in_browser(app) as page:
        page.goto(page.url.split("#")[0] + "#/tests/new")
        page.get_by_text("Gereksinim metninden birden fazla taslak").click()
        page.get_by_label("Gereksinim metni").fill(body["text"])
        page.get_by_role("button", name="Metinden taslaklar üret").click()
        page.get_by_text("Şifre alanını gör").click()
        page.get_by_role("button", name="Kaydet", exact=True).last.click()
        expect(page.get_by_text("Kaydedildi")).to_be_visible()
    assert len(admin.get("/api/tests").json()) == 1


def test_invented_secret_reference_is_asked_again():
    replies = iter(['{"scenarios": ["{{secret:deneme-parolasi}} ile giriş yap"]}',
                    '{"scenarios": ["deneme-parolasi ile giriş yap"]}'])
    asked = []

    def complete(system, user):
        asked.append(user)
        return next(replies)

    assert split_requirements(complete, "Parola deneme-parolasi ile giriş yapılır.") == ["deneme-parolasi ile giriş yap"]
    assert "Metinde olmayan" in asked[1]
    kept = '{"scenarios": ["{{secret:parola}} ile giriş yap"]}'
    assert split_requirements(lambda s, u: kept, "{{secret:parola}} ile giriş yapılır.") == ["{{secret:parola}} ile giriş yap"]

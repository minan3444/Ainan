"""AI katmanı testleri. Gerçek sağlayıcıya istek gitmez."""
import json

import httpx
import pytest

from app.adapters import ai
from app.adapters.db import AuditEntry, LlmSettings
from app.adapters.llm import Claude, Gemini, LLMError, OpenAICompatible
from app.adapters.vault import Vault
from app.application.generate import ATTEMPTS, draft_test
from test_platform import app, client, db  # noqa: F401  (fixtures)

KEY = "sk-test-only-not-a-real-key"
CLAUDE_URL = "https://api.anthropic.com"
GOOD = json.dumps({"name": "n", "steps": [
    {"action": "goto", "url": "{{base_url}}"},
    {"action": "assert_visible", "target": {"text": "Giriş"}}]})


def fake(payload, status=200, seen=None):
    def handle(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload)
    return httpx.Client(transport=httpx.MockTransport(handle))


def test_gemini_request_and_response():
    seen = []
    reply = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "ok"}]}}]}
    model = Gemini("m", KEY, "https://g.test", fake(reply, seen=seen))
    assert model.complete("s", "u") == "ok"
    assert str(seen[0].url) == "https://g.test/v1beta/models/m:generateContent"
    assert seen[0].headers["x-goog-api-key"] == KEY


def test_openai_compatible_and_errors():
    reply = {"choices": [{"message": {"content": "ok"}}]}
    assert OpenAICompatible("m", "", "http://l.test/v1", fake(reply)).complete("s", "u") == "ok"
    for status, text in [(401, "geçersiz"), (302, "HTTP 302")]:
        with pytest.raises(LLMError, match=text):
            OpenAICompatible("m", KEY, "http://l.test/v1", fake({}, status)).complete("s", "u")


@pytest.mark.parametrize("model, has_fallback", [("claude-opus-5-6", True), ("claude-haiku-4-5", False)])
def test_claude_uses_official_sdk(model, has_fallback):
    seen = []
    message = {"id": "x", "type": "message", "role": "assistant", "model": model,
               "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
               "usage": {"input_tokens": 1, "output_tokens": 1}}
    assert Claude(model, KEY, CLAUDE_URL, fake(message, seen=seen)).complete("s", "u") == "ok"
    assert ("fallbacks" in json.loads(seen[0].content)) == has_fallback
    with pytest.raises(LLMError, match="refusal"):
        Claude(model, KEY, CLAUDE_URL, fake({**message, "stop_reason": "refusal"})).complete("s", "u")


def test_draft_retries_then_succeeds():
    replies = iter(["bozuk", GOOD])
    prompts = []
    case = draft_test(lambda s, u: prompts.append(u) or next(replies), "giriş görünsün", "- button")
    assert case.name == "n" and "geçersizdi" in prompts[1]


@pytest.mark.parametrize("bad", [
    GOOD.replace("{{base_url}}", "https://evil.test"),
    GOOD.replace('"assert_visible"', '"click"'),
    GOOD.replace('"steps": [', '"steps": [{"action":"fill","target":{"label":"a"},"value":"{{secret:x}}"},'),
])
def test_unsafe_draft_is_rejected(bad):
    calls = []
    with pytest.raises(ValueError):
        draft_test(lambda s, u: calls.append(1) or bad, "giriş yap", "")
    assert len(calls) == ATTEMPTS


def test_key_is_encrypted_hidden_and_bound_to_address(app, db):  # noqa: F811
    admin = client(app, "admin")
    body = {"provider": "anthropic", "model": "claude-opus-5-6", "base_url": CLAUDE_URL, "api_key": KEY}
    assert admin.put("/api/settings/ai", json=body).status_code == 200
    assert KEY not in admin.get("/api/settings/ai").text
    with db.begin() as session:
        assert KEY not in session.get(LlmSettings, 1).api_key
        assert KEY not in str([e.detail for e in session.query(AuditEntry)])
    admin.put("/api/settings/ai", json={**body, "api_key": ""})
    assert admin.get("/api/settings/ai").json()["current"]["has_key"]
    admin.put("/api/settings/ai", json={**body, "provider": "openai_compatible", "api_key": "",
                                        "base_url": "http://localhost:11434/v1"})
    assert not admin.get("/api/settings/ai").json()["current"]["has_key"]


def test_settings_guards(app, tmp_path):  # noqa: F811
    body = {"provider": "anthropic", "model": "m", "base_url": "https://evil.test", "api_key": KEY}
    admin = client(app, "admin")
    assert admin.put("/api/settings/ai", json=body).status_code == 422
    invalid = admin.put("/api/settings/ai", json={**body, "model": "a b"})
    assert invalid.status_code == 422 and KEY not in invalid.text
    assert client(app, "designer").get("/api/settings/ai").status_code == 403
    assert client(app, "designer").post("/api/drafts", json={
        "sentence": "giriş yap", "environment_id": 1}).status_code == 502  # ayar yok


def test_draft_endpoint(app, monkeypatch):  # noqa: F811
    pages = []
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, s, u: pages.append(u) or GOOD)
    admin = client(app, "admin")
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    response = admin.post("/api/drafts", json={"sentence": "giriş görünsün", "environment_id": 1})
    assert response.status_code == 200 and "assert_visible" in response.json()["source"]
    assert "Giriş" in pages[0]  # gerçek sayfanın özeti gönderildi


def test_vault_roundtrip(tmp_path):
    vault = Vault(tmp_path / "k")
    token = vault.encrypt(KEY)
    assert token != KEY and Vault(tmp_path / "k").decrypt(token) == KEY
    with pytest.raises(ValueError):
        Vault(tmp_path / "other").decrypt(token)

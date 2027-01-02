"""AI katmanı testleri. Gerçek sağlayıcıya istek gitmez."""
import json
import ssl
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.adapters.assistant import ai
from app.adapters.persistence.db import AuditEntry, LlmSettings
from app.adapters.assistant.llm import Claude, Gemini, LLMError, OpenAICompatible
from app.adapters.running.runners.web import WebRunner
from app.adapters.access.vault import Vault
from app.application.generate import ATTEMPTS, draft_test
from app.domain.model import TestCase
from app.domain.page import after_summary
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
    model = Gemini("m", KEY, "https://g.test", http=fake(reply, seen=seen))
    assert model.complete("s", "u") == "ok"
    assert str(seen[0].url) == "https://g.test/v1beta/models/m:generateContent"
    assert seen[0].headers["x-goog-api-key"] == KEY


def test_openai_compatible_and_errors():
    reply = {"choices": [{"message": {"content": "ok"}}]}
    assert OpenAICompatible("m", "", "http://l.test/v1", http=fake(reply)).complete("s", "u") == "ok"
    for status, text in [(401, "geçersiz"), (302, "HTTP 302")]:
        with pytest.raises(LLMError, match=text):
            OpenAICompatible("m", KEY, "http://l.test/v1", http=fake({}, status)).complete("s", "u")


@pytest.mark.parametrize("model, has_fallback", [("claude-opus-5-6", True), ("claude-haiku-4-5", False)])
def test_claude_uses_official_sdk(model, has_fallback):
    seen = []
    message = {"id": "x", "type": "message", "role": "assistant", "model": model,
               "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
               "usage": {"input_tokens": 1, "output_tokens": 1}}
    assert Claude(model, KEY, CLAUDE_URL, http=fake(message, seen=seen)).complete("s", "u") == "ok"
    assert ("fallbacks" in json.loads(seen[0].content)) == has_fallback
    with pytest.raises(LLMError, match="refusal"):
        Claude(model, KEY, CLAUDE_URL, http=fake({**message, "stop_reason": "refusal"})).complete("s", "u")


def test_draft_retries_then_succeeds():
    replies = iter(["bozuk", GOOD])
    prompts = []
    case = draft_test(lambda s, u: prompts.append(u) or next(replies), "giriş görünsün", "- button")
    assert case.name == "n" and "geçersizdi" in prompts[1]


def test_draft_without_expectation_and_with_address_in_value():
    reply = json.dumps({"name": "n", "steps": [{"action": "goto", "value": "{{base_url}}"},
                                               {"action": "click", "target": {"text": "Giriş"}}]})
    report = {}
    case = draft_test(lambda s, u: reply, "sayfayı aç ve Giriş'e tıkla", "", report=report)
    assert case.steps[0].url == "{{base_url}}" and case.steps[0].value is None and len(case.steps) == 2
    assert TestCase.model_validate(case.model_dump(exclude_none=True))  # doğrulamasız test kaydedilebilir
    with pytest.raises(ValueError, match="en az bir adım"):
        TestCase.model_validate({"name": "boş", "steps": []})


@pytest.mark.parametrize("bad", [
    GOOD.replace("{{base_url}}", "https://evil.test"),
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


def test_draft_progress_shows_the_real_stages(app, monkeypatch):  # noqa: F811
    admin, seen = client(app, "admin"), []
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    replies = iter(["bozuk", GOOD])

    def answer(self, system, user):
        seen.append(admin.get("/api/drafts/progress/abc").json()["stages"])
        return next(replies)

    monkeypatch.setattr(OpenAICompatible, "complete", answer)
    response = admin.post("/api/drafts", json={"sentence": "giriş görünsün", "environment_id": 1, "progress": "abc"})
    assert response.status_code == 200
    assert seen[0] == ["Sayfa okunuyor", "Yapay zekâ adımları yazıyor"]
    assert seen[1][-3:] == ["Adımlar sayfada kontrol ediliyor", "Hata: yanıtta JSON yok",
                            "Yapay zekâ yeniden yazıyor (2. deneme)"]
    assert admin.get("/api/drafts/progress/abc").json() == {"stages": []}  # biten taslağın kaydı tutulmaz


def test_continuation_runs_the_steps_and_returns_only_new_ones(app, monkeypatch):  # noqa: F811
    prompts = []
    reply = json.dumps({"name": "n", "steps": [
        {"action": "goto", "url": "{{base_url}}"},
        {"action": "click", "target": {"role": "button", "name": "Giriş"}}]})
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, s, u: prompts.append(u) or reply)
    admin = client(app, "admin")
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    before = {"name": "n", "steps": [{"action": "goto", "url": "{{base_url}}"},
                                     {"action": "fill", "target": {"label": "Kullanıcı adı"}, "value": "gizli-kullanici"}]}
    body = {"sentence": "Giriş butonuna tıkla", "environment_id": 1, "after": json.dumps(before)}
    response = admin.post("/api/drafts", json=body)
    assert response.status_code == 200, response.text
    assert [s["action"] for s in response.json()["case"]["steps"]] == ["click"]  # yalnız yeni adımlar
    assert "DEVAMI" in prompts[0] and 'button "Giriş"' in prompts[0] and "gizli-kullanici" not in prompts[0]
    before["steps"].append({"action": "click", "target": {"text": "Yok böyle bir yazı"}})
    failed = admin.post("/api/drafts", json={**body, "after": json.dumps(before)})
    assert failed.status_code == 422 and "3. adım çalışmadı" in failed.json()["detail"]
    assert len(prompts) == 1  # adım çalışmadıysa yapay zekâya hiçbir şey gönderilmez
    assert "- text:" not in prompts[0] and "- paragraph" not in prompts[0]
    before["steps"].pop()
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m", "full_page": True,
                                        "base_url": "http://localhost:11434/v1"})
    assert admin.get("/api/settings/ai").json()["current"]["full_page"] is True
    assert admin.post("/api/drafts", json={**body, "after": json.dumps(before)}).status_code == 200
    assert "- text:" in prompts[1] and "gizli-kullanici" not in prompts[1]  # tüm yazılar; girilen değer yine yok


def test_page_after_steps_is_sent_without_its_data():
    seen = after_summary('- heading "Accounts" [level=1]\n- cell "13344"\n- text: $515.50\n- paragraph: "Amount: $"\n'
                         '- textbox\n- combobox:\n  - option "13344"\n- link "john"\n- paragraph: Welcome John Smith', {"john"})
    assert seen == '- heading "Accounts"\n- yazı "Amount:"\n- textbox\n- combobox\n- option "***"\n- link "***"'


def test_vault_roundtrip(tmp_path):
    vault = Vault(tmp_path / "k")
    token = vault.encrypt(KEY)
    assert token != KEY and Vault(tmp_path / "k").decrypt(token) == KEY
    with pytest.raises(ValueError):
        Vault(tmp_path / "other").decrypt(token)


@pytest.fixture
def https_server(tmp_path):
    """Kurum içi ağ geçidi gibi: özel kök sertifikalı yerel HTTPS sunucusu."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    start = datetime.now(timezone.utc) - timedelta(minutes=1)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(start).not_valid_after(start + timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
            .sign(key, hashes.SHA256()))
    cert_file, key_file = tmp_path / "ca.pem", tmp_path / "key.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    paths = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            paths.append(self.path)
            self.rfile.read(int(self.headers["Content-Length"]))
            if self.path.startswith("/redirect"):
                self.send_response(307)
                self.send_header("Location", "/stolen")
                self.end_headers()
                return
            body = json.dumps({"choices": [{"finish_reason": "stop", "message": {
                "content": "<think>{plan}</think>\nok"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_file, key_file)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"https://localhost:{server.server_port}", str(cert_file), paths
    server.shutdown()


def test_corporate_certificate_and_qwen_thinking(https_server):
    url, ca_file, _ = https_server
    with pytest.raises(LLMError, match="sertifika"):  # tanınmayan sertifikaya güvenilmez
        OpenAICompatible("qwen", KEY, url).complete("s", "u")
    assert OpenAICompatible("qwen", KEY, url, ca_file).complete("s", "u") == "ok"
    with pytest.raises(LLMError, match="llm_ca_file"):
        OpenAICompatible("qwen", KEY, url, ca_file + ".yok").complete("s", "u")


@pytest.mark.parametrize("provider", [OpenAICompatible, Claude, Gemini])
def test_redirect_is_never_followed(https_server, provider):
    url, ca_file, paths = https_server
    with pytest.raises(LLMError, match="HTTP 307"):
        provider("m", KEY, url + "/redirect", ca_file).complete("s", "u")
    assert not any(p.startswith("/stolen") for p in paths)


def test_claude_gateway_gets_no_beta_fields():
    seen = []
    message = {"id": "x", "type": "message", "role": "assistant", "model": "m",
               "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
               "usage": {"input_tokens": 1, "output_tokens": 1}}
    model = Claude("claude-opus-5-6", KEY, "https://claude.kurum.test", http=fake(message, seen=seen))
    assert model.complete("s", "u") == "ok"
    assert "fallbacks" not in json.loads(seen[0].content)
    assert seen[0].url.host == "claude.kurum.test"


def test_remote_address_must_be_https(db, tmp_path):  # noqa: F811
    with db.begin() as session, pytest.raises(ValueError, match="https"):
        ai.save_settings(session, Vault(tmp_path / "k"), ["http://llm.kurum.test/v1"], "a",
                         "openai_compatible", "qwen", "http://llm.kurum.test/v1", KEY)


@pytest.mark.parametrize("error, expected", [
    (httpx.ReadTimeout("x"), "yanıt vermedi"),
    (httpx.ConnectTimeout("x"), "bağlanılamadı"),
    (httpx.ConnectError("x"), "bağlanılamadı"),
])
def test_slow_reply_is_not_reported_as_unreachable(error, expected):
    def fail(request):
        raise error

    model = Gemini("m", "k", "https://x", http=httpx.Client(transport=httpx.MockTransport(fail)))
    with pytest.raises(LLMError, match=expected):
        model.complete("s", "u")


def test_page_is_read_once_and_busy_provider_is_retried(app, monkeypatch):  # noqa: F811
    reads, calls = [], []
    original = WebRunner.describe_page
    monkeypatch.setattr(WebRunner, "describe_page", lambda self, url: reads.append(url) or original(self, url))

    def complete(self, system, user):
        calls.append(user)
        if len(calls) == 1:
            raise LLMError("sağlayıcı hatası (HTTP 503)")
        return GOOD

    monkeypatch.setattr(OpenAICompatible, "complete", complete)
    monkeypatch.setattr("app.api.drafting.time.sleep", lambda seconds: None)
    admin = client(app, "admin")
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    for _ in range(2):
        assert admin.post("/api/drafts", json={"sentence": "giriş görünsün", "environment_id": 1}).status_code == 200
    assert len(reads) == 1 and len(calls) == 3


def test_failed_draft_is_logged_without_the_sentence(app, monkeypatch):  # noqa: F811
    logged = []
    monkeypatch.setattr("app.api.drafting.log.warning", lambda event, extra: logged.append((event, extra["data"])))
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, s, u: '{"missing": "Şube düğmesi"}')
    admin = client(app, "admin")
    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    reply = admin.post("/api/drafts", json={"sentence": "12345678901 yaz", "environment_id": 1})
    assert reply.status_code == 422 and "görüntüden" in reply.json()["detail"]
    assert logged[0][0] == "draft_failed" and "Şube düğmesi" in logged[0][1]["missing"]
    assert "12345678901" not in str(logged)

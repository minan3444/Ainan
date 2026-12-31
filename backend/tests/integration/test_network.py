"""aga-acik-baslat / uzak-makine-baslat: sertifika, sırsız paket ve ilk kurulum soruları."""
import socket
import ssl
import threading
import time
import zipfile

import httpx
import uvicorn

from app.cli import common, network, server
from test_platform import app, db  # noqa: F401  (fixtures)


def test_certificate_is_accepted_and_reused(app, tmp_path):  # noqa: F811
    assert network.certificate(tmp_path, ["localhost", "127.0.0.1"])
    assert not network.certificate(tmp_path, ["127.0.0.1"])  # aynı adlar: yeniden üretilmez
    cert, key = tmp_path / network.CERT, tmp_path / network.KEY
    assert server.cert_names(cert) == ["localhost", "127.0.0.1"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app.user_middleware[-1].kwargs["allowed_hosts"].append("127.0.0.1")
    running = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                                            ssl_certfile=cert, ssl_keyfile=key))
    thread = threading.Thread(target=running.run)
    thread.start()
    try:
        while not running.started:
            time.sleep(0.05)
        context = ssl.create_default_context(cafile=str(cert))
        assert httpx.get(f"https://127.0.0.1:{port}/health", verify=context).json() == {"status": "ok"}
    finally:
        running.should_exit = True
        thread.join()
    assert network.certificate(tmp_path, ["127.0.0.1", "yeni-ad"])  # adres değişti


def test_package_has_no_secrets(tmp_path):
    assert network.certificate(tmp_path, ["localhost"])
    for name in ("backend/app/cli/x.py", "backend/app/cli/__pycache__/x.pyc", "backend/app/.ruff_cache/a.txt",
                 "backend/app/gizli.key", "backend/tests/t.py", "config/tap.yaml", "config/.env", "config/ca.pem",
                 "requirements.lock", ".env", "data/master.key", "data/tap.db"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x")
    with zipfile.ZipFile(network.package(tmp_path)) as archive:
        assert sorted(archive.namelist()) == ["backend/app/cli/x.py", "config/tap.yaml", network.CERT,
                                              "requirements.lock"]


def test_corporate_certificate_is_not_replaced(tmp_path, monkeypatch):
    assert network.certificate(tmp_path, ["localhost"])
    cert = tmp_path / network.CERT
    before = cert.read_bytes()
    monkeypatch.setattr(network, "self_made", lambda _: False)  # kurumun sertifikası
    assert not network.certificate(tmp_path, ["localhost", "baska-ad"]) and cert.read_bytes() == before
    with zipfile.ZipFile(network.package(tmp_path)) as archive:
        assert network.CERT not in archive.namelist()


def test_remote_machine_asks_once(tmp_path, monkeypatch):
    for name in ("TAP_AGENT_SERVER", "TAP_AGENT_TOKEN", "TAP_AGENT_BROWSER"):
        monkeypatch.setenv(name, "")
    started = []
    real = common.load_config()
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(common, "load_config", lambda: real)
    monkeypatch.setattr("builtins.input", lambda prompt: "https://sunucu:8443/" if "adresi" in prompt else "2")
    monkeypatch.setattr("getpass.getpass", lambda _: "anahtar-123")
    monkeypatch.setattr(server, "agent", lambda url, slots, ca, config: started.append((url, config.browser_channel)) or 0)
    assert network.remote_machine() == 0 and started == [("https://sunucu:8443", "msedge")]
    saved = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "TAP_AGENT_TOKEN=anahtar-123" in saved and "TAP_AGENT_BROWSER=msedge" in saved
    monkeypatch.setattr("builtins.input", lambda _: (_ for _ in ()).throw(AssertionError("yeniden sordu")))
    assert network.remote_machine() == 0

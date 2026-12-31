"""Gerçek HTTPS sunucusu: `tap agent` döngüsü ve `tap plan --server` uçtan uca (kendi imzalı sertifika)."""
import datetime as dt
import ipaddress
import socket
import threading
import time
from xml.etree import ElementTree

import httpx
import pytest
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.adapters.running import agent as agent_client
from app.adapters.ops.config import load_config
from app.cli import main
from test_data_reports import make_plan
from test_platform import app, client, db  # noqa: F401  (fixtures)


@pytest.fixture
def certificate(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
            .add_extension(x509.KeyUsage(True, False, True, False, False, True, False, False, False),
                           critical=True)
            .sign(key, hashes.SHA256()))
    cert_file, key_file = tmp_path / "c.pem", tmp_path / "k.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    return str(cert_file), str(key_file)


def test_agent_and_pipeline_over_https(app, certificate, tmp_path, monkeypatch, capsys):  # noqa: F811
    cert, key = certificate
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app.user_middleware[-1].kwargs["allowed_hosts"].append("127.0.0.1")
    admin = client(app, "admin")
    make_plan(admin)
    token = lambda **body: admin.post("/api/agents", json=body).json()["token"]
    agent_key = token(name="vm1", kind="agent")
    pipeline_key = token(name="azure", kind="pipeline", team_id=1)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                                           ssl_certfile=cert, ssl_keyfile=key))
    serving = threading.Thread(target=server.run)
    serving.start()
    while not server.started:
        time.sleep(0.05)
    url, stop = f"https://127.0.0.1:{port}", threading.Event()
    worker = threading.Thread(target=agent_client.work,
                              args=(url, agent_key, load_config(), stop, 2, cert))
    try:
        with pytest.raises(httpx.ConnectError):  # tanınmayan sertifika reddedilir
            agent_client.client(url, agent_key).post("/api/agent/poll")
        worker.start()
        monkeypatch.setenv("TAP_PIPELINE_TOKEN", pipeline_key)
        report = tmp_path / "junit.xml"
        code = main(["plan", "gece", "--server", url, "--ca", cert, "--junit", str(report),
                     "--timeout", "1"])
        assert code == 1  # bir veri satırı bilerek kalıyor
        assert "1/2 koşum geçti" in capsys.readouterr().out
        assert ElementTree.parse(report).getroot().get("failures") == "1"
    finally:
        stop.set()
        if worker.is_alive():
            worker.join()
        server.should_exit = True
        serving.join()

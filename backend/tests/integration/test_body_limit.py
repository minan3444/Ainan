"""Çok büyük istek reddedilir (boyutu bildirilse de bildirilmese de); normal istek geçer."""
from app.adapters.access.vault import Vault
from app.adapters.ops.config import load_config
from app.api.main import create_app
from test_platform import client, db  # noqa: F401  (fixtures)


def test_large_body_is_refused(db, tmp_path):  # noqa: F811
    app = create_app(db, tmp_path, ["testserver"], load_config(), Vault(tmp_path / "k"))
    api = client(app, "admin")
    body = b'{"username":"a","password":"' + b"x" * 3_000_000 + b'"}'
    headers = {"content-type": "application/json"}
    assert api.post("/api/login", content=body, headers=headers).status_code == 413
    chunks = (body[i:i + 100_000] for i in range(0, len(body), 100_000))
    assert api.post("/api/login", content=chunks, headers=headers).status_code == 413
    assert api.post("/api/projects", json={"name": "küçük"}).status_code < 300
    # uzak makine adresi daha büyük gövde alır; anahtarsız yine reddedilir
    assert api.post("/api/agent/jobs/x/steps", content=body, headers=headers).status_code != 413

"""Veritabanı, güvenlik, API ve worker testleri (geçici veritabanı ile)."""
import os
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient

from app import cli
from app.adapters.access import audit, security
from app.adapters.persistence import repository
from app.adapters.persistence.db import AuditEntry, Base, Run, connect, migrate, now
from app.adapters.ops.config import load_config
from app.adapters.ops.files import load_yaml
from app.adapters.access.vault import Vault
from app.adapters.running.worker import run_one
from app.api.main import create_app
from app.adapters.ops.logs import redact
from test_run import ROOT

PASSWORD = "test-only-password"
SOURCE = (ROOT / "examples/login.yaml").read_text(encoding="utf-8").replace(
    "../backend/tests/fixtures/demo_login.html", '"{{base_url}}"')


def drop_everything(url):
    assert "test" in (make_url(url).database or "").lower(), "yalnız test veritabanı silinir"
    engine = create_engine(url)
    with engine.begin() as connection:
        Base.metadata.drop_all(connection)
        connection.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    engine.dispose()


@pytest.fixture
def db(tmp_path):
    # TAP_TEST_DATABASE_URL ile aynı testler gerçek sunucuda koşulur (adında "test" olan boş db).
    url = os.environ.get("TAP_TEST_DATABASE_URL")
    if url:
        drop_everything(url)
    else:
        url = f"sqlite:///{(tmp_path / 't.db').as_posix()}"
    migrate(url)
    database = connect(url)
    with database.begin() as session:
        repository.seed(session, (ROOT / "backend/tests/fixtures/demo_login.html").as_uri())
        for role in security.ROLES:
            security.create_user(session, role, PASSWORD, role)
    return database


@pytest.fixture
def app(db, tmp_path):
    return create_app(db, tmp_path / "art", ["testserver"], load_config(), Vault(tmp_path / "k"))


def client(app, role=None):
    c = TestClient(app, headers={"X-Requested-With": "tap"})
    if role:
        assert c.post("/api/login", json={"username": role, "password": PASSWORD}).status_code == 200
    return c


def test_migration_matches_models(db):
    with db.begin() as session:
        context = MigrationContext.configure(session.connection())
        assert compare_metadata(context, Base.metadata) == []


def test_save_run_and_version(app, db, tmp_path):
    designer = client(app, "designer")
    test_id = designer.post("/api/tests", json={"source": SOURCE}).json()["id"]
    assert designer.put(f"/api/tests/{test_id}", json={"source": SOURCE}).status_code == 200
    assert designer.get(f"/api/tests/{test_id}").json()["version"] == 2
    job = designer.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    assert run_one(db, load_config(), tmp_path / "art")
    detail = designer.get(f"/api/runs/{job}").json()
    assert detail["status"] == "passed", detail
    assert len(detail["steps"]) == 5 and "demo-only-pass" not in str(detail)
    assert designer.get("/api/dashboard").json()["pass_rate"] == 100
    assert not run_one(db, load_config(), tmp_path / "art")


def test_failed_run_serves_screenshot_only_when_logged_in(app, db, tmp_path):
    admin = client(app, "admin")
    source = SOURCE.replace('{text: "Hoş geldiniz"}', "{text: Yok}")
    test_id = admin.post("/api/tests", json={"source": source}).json()["id"]
    job = admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    run_one(db, load_config(), tmp_path / "art")
    assert admin.get(f"/api/runs/{job}").json()["status"] == "failed"
    image = f"/api/runs/{job}/steps/5/screenshot"
    assert admin.get(image).headers["content-type"] == "image/png"
    assert client(app).get(image).status_code == 401


@pytest.mark.parametrize("role, save, run, log", [
    (None, 401, 401, 401), ("viewer", 403, 403, 403), ("runner", 403, 404, 403),
    ("designer", 201, 404, 403), ("admin", 201, 404, 200),
])
def test_roles(app, role, save, run, log):
    c = client(app, role)
    assert c.post("/api/tests", json={"source": SOURCE}).status_code == save
    assert c.post("/api/runs", json={"test_id": 99, "environment_id": 1}).status_code == run
    assert c.get("/api/audit").status_code == log


def test_csrf_header_host_and_security_headers(app):
    body = {"username": "admin", "password": PASSWORD}
    assert TestClient(app).post("/api/login", json=body).status_code == 403
    assert client(app).get("/api/me", headers={"host": "evil.test"}).status_code == 400
    response = client(app).get("/api/me")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    cookie = client(app).post("/api/login", json=body).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_lockout_and_logout(app, db):
    c = client(app)
    for _ in range(security.MAX_FAILURES):
        assert c.post("/api/login", json={"username": "viewer", "password": "x"}).status_code == 401
    assert c.post("/api/login", json={"username": "viewer", "password": PASSWORD}).status_code == 401
    admin = client(app, "admin")
    token = admin.cookies["tap_session"]
    admin.post("/api/logout")
    with db.begin() as session:
        assert security.session_user(session, token) is None


def test_weak_password_is_rejected(db):
    with db.begin() as session, pytest.raises(ValueError, match="en az"):
        security.create_user(session, "kisa", "123", "viewer")


def test_invalid_test_is_rejected_with_reason(app):
    response = client(app, "designer").post("/api/tests", json={"source": "name: x\nsteps: []"})
    assert response.status_code == 422 and "en az bir adım" in response.json()["detail"]
    with pytest.raises(ValueError, match="takma"):
        load_yaml("a: &x [1]\nb: *x")


def test_audit_chain_detects_tampering(db):
    with db.begin() as session:
        audit.record(session, "a", "one")
        audit.record(session, "b", "two")
        assert audit.verify(session)
        session.get(AuditEntry, 1).actor = "baskasi"
        assert not audit.verify(session)


def test_interrupted_run_is_retried_then_marked_error(app, db):
    c = client(app, "designer")
    test_id = c.post("/api/tests", json={"source": SOURCE}).json()["id"]
    job = c.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    for attempt in (1, 2):
        with db.begin() as session:
            assert repository.claim_next(session).attempts == attempt
        with db.begin() as session:  # worker çökmüş gibi
            session.get(Run, job).lease_until = now() - timedelta(seconds=1)
    with db.begin() as session:
        assert repository.claim_next(session) is None
        assert session.get(Run, job).status == "error"


def test_cli_init_and_add_user(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'cli.db').as_posix()}")
    monkeypatch.setattr("getpass.getpass", lambda _: PASSWORD)
    assert cli.main(["init"]) == 0
    assert cli.main(["init"]) == 0  # ikinci kez çalıştırmak zararsız
    assert cli.main(["user", "ayse", "--role", "admin"]) == 0
    assert cli.main(["user", "ayse"]) == 2
    assert PASSWORD not in "".join(capsys.readouterr())


def test_product_name_and_logo_are_served(app):
    web = client(app)
    assert "Ainan" in web.get("/").text
    for name, kind in (("/logo.jpg", "image/jpeg"), ("/mark.png", "image/png")):
        image = web.get(name)
        assert image.status_code == 200 and image.headers["content-type"] == kind


def test_typed_passwords_cannot_poison_log_masking(app):
    client(app).post("/api/login", json={"username": "yok", "password": "e"})
    admin = client(app, "admin")
    admin.post("/api/users", json={"username": "k1", "password": "kisa", "role": "viewer"})
    admin.post("/api/password", json={"old": "x", "new": "e"})
    assert redact("deneme kisa metin") == "deneme kisa metin"

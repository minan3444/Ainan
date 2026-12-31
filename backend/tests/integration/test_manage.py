"""Adım blokları, ortam ve kullanıcı yönetimi."""
from sqlalchemy import select

from app.adapters.persistence import repository
from app.adapters.persistence.db import Environment
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from test_platform import SOURCE as PLAIN
from test_platform import PASSWORD, app, client, db  # noqa: F401  (fixtures)

GOTO = {"action": "goto", "url": "{{base_url}}"}
SEE = {"action": "assert_visible", "target": {"role": "button", "name": "Giriş"}}
SOURCE = ('{"name": "bloklu", "steps": [{"action": "use", "value": "Aç"},'
          ' {"action": "assert_visible", "target": {"text": "Kullanıcı"}}]}')


def test_block_is_expanded_and_changes_apply(app, db, tmp_path):  # noqa: F811
    api = client(app, "designer")
    assert api.post("/api/tests", json={"source": SOURCE}).status_code == 422  # blok yok
    block = api.post("/api/blocks", json={"name": "Aç", "steps": [GOTO]}).json()["id"]
    test_id = api.post("/api/tests", json={"source": SOURCE.replace("text", "label").replace(
        '"Kullanıcı"', '"Şifre"')}).json()["id"]
    assert api.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": [GOTO, SEE]}).status_code == 200
    job = api.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    run_one(db, load_config(), tmp_path / "art")
    detail = api.get(f"/api/runs/{job}").json()
    assert detail["status"] == "passed" and len(detail["steps"]) == 3, detail


def test_block_rules(app):  # noqa: F811
    api = client(app, "designer")
    nested = {"name": "a", "steps": [{"action": "use", "value": "b"}]}
    assert api.post("/api/blocks", json=nested).status_code == 422
    block = api.post("/api/blocks", json={"name": "Aç", "steps": [GOTO]}).json()["id"]
    assert api.put(f"/api/blocks/{block}", json={"name": "Başka", "steps": [GOTO]}).status_code == 422
    assert client(app, "runner").post("/api/blocks", json=nested).status_code == 403


def test_convert_roundtrip(app):  # noqa: F811
    api = client(app, "viewer")
    source = api.post("/api/convert", json={"case": {"name": "Ş", "steps": [GOTO]}}).json()["source"]
    assert "name: Ş" in source
    assert api.post("/api/convert", json={"source": source}).json()["case"]["steps"] == [GOTO]
    assert api.post("/api/convert", json={"source": "a: [*b]"}).status_code == 422


def test_environment_rules(app):  # noqa: F811
    admin = client(app, "admin")
    body = {"name": "uat", "variables": {"base_url": "https://uat.test"}}
    assert admin.post("/api/environments", json=body).status_code == 201
    assert admin.post("/api/environments", json=body).status_code == 422
    bad = {"name": "x", "variables": {"base_url": "javascript:1"}}
    assert admin.post("/api/environments", json=bad).status_code == 422
    assert client(app, "designer").post("/api/environments", json=body).status_code == 403


def test_user_lifecycle(app):  # noqa: F811
    admin = client(app, "admin")
    ids = {u["username"]: u["id"] for u in admin.get("/api/users").json()}
    runner = client(app, "runner")
    disabled = {"role": "runner", "active": False}
    assert admin.put(f"/api/users/{ids['runner']}", json=disabled).status_code == 200
    assert runner.get("/api/me").status_code == 401                       # oturum kapandı
    login = {"username": "runner", "password": PASSWORD}
    assert client(app).post("/api/login", json=login).status_code == 401  # giriş yapamaz
    assert admin.put(f"/api/users/{ids['admin']}", json={"role": "viewer", "active": True}).status_code == 422
    assert admin.post("/api/users", json={"username": "k1", "password": "kisa", "role": "viewer"}).status_code == 422
    assert client(app, "designer").get("/api/users").status_code == 403


def test_change_password(app):  # noqa: F811
    first, second = client(app, "viewer"), client(app, "viewer")
    new = "another-test-password"
    assert first.post("/api/password", json={"old": "yanlis", "new": new}).status_code == 422
    assert first.post("/api/password", json={"old": PASSWORD, "new": new}).status_code == 200
    assert first.get("/api/me").status_code == 200 and second.get("/api/me").status_code == 401
    assert client(app).post("/api/login", json={"username": "viewer", "password": new}).status_code == 200


def test_unused_environment_can_be_deleted_but_used_one_is_kept(app, db):  # noqa: F811
    admin = client(app, "admin")
    spare = admin.post("/api/environments", json={"name": "bos", "variables": {"base_url": "https://bos.kurum.local"}}).json()["id"]
    assert client(app, "designer").delete(f"/api/environments/{spare}").status_code == 403
    assert admin.delete(f"/api/environments/{spare}").status_code == 200
    assert admin.delete(f"/api/environments/{spare}").status_code == 404
    with db.begin() as session:
        test = repository.save_test(session, PLAIN, "admin")
        first = session.scalars(select(Environment)).first().id
        repository.enqueue(session, test.id, first, "admin")
    admin.post("/api/environments", json={"name": "diger", "variables": {"base_url": "https://d.kurum.local"}})
    refused = admin.delete(f"/api/environments/{first}")
    assert refused.status_code == 422 and "silinemez" in refused.json()["detail"]


def test_admin_given_password_must_be_changed_first(app):  # noqa: F811
    admin = client(app, "admin")
    body = {"username": "yeni", "password": PASSWORD, "role": "designer"}
    assert admin.post("/api/users", json=body).status_code == 201
    user = client(app)
    assert user.post("/api/login", json={"username": "yeni", "password": PASSWORD}).status_code == 200
    assert user.get("/api/me").json()["must_change_password"]
    assert user.get("/api/tests").status_code == 403
    assert user.post("/api/password", json={"old": PASSWORD, "new": PASSWORD}).status_code == 422
    assert user.post("/api/password", json={"old": PASSWORD, "new": PASSWORD + "-yeni"}).status_code == 200
    assert user.get("/api/tests").status_code == 200

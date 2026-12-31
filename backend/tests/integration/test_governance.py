"""Çift onay ve saklama süresi."""
from datetime import timedelta

from app.adapters.access import security
from app.adapters.persistence import retention
from app.adapters.persistence.db import Run, now
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from test_platform import PASSWORD, SOURCE, app, client, db  # noqa: F401  (fixtures)


def second_designer(app, db):  # noqa: F811
    with db.begin() as session:
        security.create_user(session, "onaylayan", PASSWORD, "designer")
    other = client(app)
    other.post("/api/login", json={"username": "onaylayan", "password": PASSWORD})
    return other


def test_four_eyes(app, db, tmp_path):  # noqa: F811
    db.configure(info={"four_eyes": True})
    author, other = client(app, "designer"), second_designer(app, db)
    test_id = author.post("/api/tests", json={"source": SOURCE}).json()["id"]
    run = {"test_id": test_id, "environment_id": 1}
    assert author.post("/api/runs", json=run).status_code == 422             # onaysız koşmaz
    assert author.post(f"/api/tests/{test_id}/approve", json={"version": 1}).status_code == 422
    assert other.post(f"/api/tests/{test_id}/approve", json={"version": 2}).status_code == 422
    assert other.post(f"/api/tests/{test_id}/approve", json={"version": 1}).status_code == 200
    assert author.get("/api/tests").json()[0]["approval"] == "approved"
    author.put(f"/api/tests/{test_id}", json={"source": SOURCE.replace("name:", "name: Yeni", 1)
                                              if "name: Yeni" not in SOURCE else SOURCE})
    assert author.get("/api/tests").json()[0]["approval"] == "pending"
    job = author.post("/api/runs", json=run).json()["id"]                    # eski onaylı sürüm
    run_one(db, load_config(), tmp_path / "art")
    assert author.get(f"/api/runs/{job}").json()["version"] == 1


def test_block_change_needs_new_approval(app, db, tmp_path):  # noqa: F811
    db.configure(info={"four_eyes": True})
    author, other = client(app, "designer"), second_designer(app, db)
    goto = {"action": "goto", "url": "{{base_url}}"}
    block = author.post("/api/blocks", json={"name": "Aç", "steps": [goto]}).json()["id"]
    source = ('{"name": "b", "steps": [{"action": "use", "value": "Aç"},'
              ' {"action": "assert_visible", "target": {"label": "Şifre"}}]}')
    test_id = author.post("/api/tests", json={"source": source}).json()["id"]
    other.post(f"/api/tests/{test_id}/approve", json={"version": 1})
    extra = {"action": "click", "target": {"text": "Yok"}}
    author.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": [goto, extra]})
    job = author.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    run_one(db, load_config(), tmp_path / "art")
    detail = author.get(f"/api/runs/{job}").json()
    assert detail["status"] == "passed" and len(detail["steps"]) == 2, detail  # onaylanan adımlar


def test_without_four_eyes_nothing_changes(app):  # noqa: F811
    author = client(app, "designer")
    author.post("/api/tests", json={"source": SOURCE})
    assert author.get("/api/tests").json()[0]["approval"] is None


def test_old_screenshots_are_removed(app, db, tmp_path):  # noqa: F811
    api = client(app, "admin")
    failing = SOURCE.replace("Hoş geldiniz", "Olmayan yazı")
    test_id = api.post("/api/tests", json={"source": failing}).json()["id"]
    job = api.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    run_one(db, load_config(), tmp_path / "art")
    folder = tmp_path / "art" / job
    assert folder.exists() and retention.clean(db, tmp_path / "art", 30) == 0
    with db.begin() as session:
        session.get(Run, job).finished_at = now() - timedelta(days=31)
    assert retention.clean(db, tmp_path / "art", 0) == 0                     # kapalı
    assert retention.clean(db, tmp_path / "art", 30) == 1
    assert not folder.exists()
    assert not any(s["screenshot"] for s in api.get(f"/api/runs/{job}").json()["steps"])

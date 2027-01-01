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


def approve(user, test_id, version=1, content=None):
    seen = content if content is not None else user.get(f"/api/tests/{test_id}").json()["content"]
    return user.post(f"/api/tests/{test_id}/approve", json={"version": version, "content": seen})


def test_four_eyes(app, db, tmp_path):  # noqa: F811
    db.configure(info={"four_eyes": True})
    author, other = client(app, "designer"), second_designer(app, db)
    test_id = author.post("/api/tests", json={"source": SOURCE}).json()["id"]
    run = {"test_id": test_id, "environment_id": 1}
    assert author.post("/api/runs", json=run).status_code == 422             # onaysız koşmaz
    assert approve(author, test_id).status_code == 422
    assert approve(other, test_id, 2).status_code == 422
    assert approve(other, test_id).status_code == 200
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
    extra = {"action": "click", "target": {"text": "Yok"}}
    seen = other.get(f"/api/tests/{test_id}").json()["content"]
    author.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": [goto, extra]})
    assert approve(other, test_id, content=seen).status_code == 422  # inceledikten sonra blok değişti
    author.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": [goto]})
    assert approve(other, test_id, content=seen).status_code == 200
    author.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": [goto, extra]})
    job = author.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
    run_one(db, load_config(), tmp_path / "art")
    detail = author.get(f"/api/runs/{job}").json()
    assert detail["status"] == "passed" and len(detail["steps"]) == 2, detail  # onaylanan adımlar


def test_block_used_twice_still_runs_after_approval(app, db, tmp_path):  # noqa: F811
    db.configure(info={"four_eyes": True})
    author, other = client(app, "designer"), second_designer(app, db)
    author.post("/api/blocks", json={"name": "Aç", "steps": [{"action": "goto", "url": "{{base_url}}"}]})
    use = '{"action": "use", "value": "Aç"}'
    check = '{"action": "assert_visible", "target": {"label": "Şifre"}}'
    test_id = author.post("/api/tests", json={"source": f'{{"name": "b", "steps": [{use}, {use}, {check}]}}'}).json()["id"]
    assert approve(other, test_id).status_code == 200
    job = author.post("/api/runs", json={"test_id": test_id, "environment_id": 1})
    assert job.status_code == 202, job.text


def test_block_editor_cannot_approve(app, db):  # noqa: F811
    db.configure(info={"four_eyes": True})
    author, other = client(app, "designer"), second_designer(app, db)
    steps = [{"action": "goto", "url": "{{base_url}}"}]
    block = author.post("/api/blocks", json={"name": "Aç", "steps": steps}).json()["id"]
    source = ('{"name": "b", "steps": [{"action": "use", "value": "Aç"},'
              ' {"action": "assert_visible", "target": {"label": "Şifre"}}]}')
    test_id = author.post("/api/tests", json={"source": source}).json()["id"]
    changed = [{**steps[0], "url": "{{base_url}}/"}]
    other.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": changed})
    author.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": changed})  # değişmeden kaydetmek aklamaz
    refused = approve(other, test_id)
    assert refused.status_code == 422 and "adım bloğunu" in refused.text
    author.put(f"/api/blocks/{block}", json={"name": "Aç", "steps": steps})
    assert approve(other, test_id).status_code == 200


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

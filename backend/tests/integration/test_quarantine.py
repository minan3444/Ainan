"""Karantina: varsayılan kapalı, süreli, gerekçeli; kapıyı yalnız karantinadaki düşürmez."""
from dataclasses import replace
from datetime import date, timedelta

from app.adapters.persistence.db import Test as Scenario
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from app.api.main import create_app
from app.adapters.access.vault import Vault
from test_platform import SOURCE, client, db  # noqa: F401  (fixtures)

BROKEN = SOURCE.replace("name: ", "name: Bozuk ", 1).replace("Hoş geldiniz", "Olmayan yazı")


def test_quarantine_is_off_by_default(db, tmp_path):  # noqa: F811
    admin = client(create_app(db, tmp_path / "art", ["testserver"], load_config(), Vault(tmp_path / "k")), "admin")
    test = admin.post("/api/tests", json={"source": BROKEN}).json()["id"]
    body = {"days": 3, "reason": "servis kararsız"}
    assert admin.put(f"/api/tests/{test}/quarantine", json=body).status_code == 422


def test_quarantined_failure_does_not_block_the_gate(db, tmp_path):  # noqa: F811
    config = replace(load_config(), quarantine_days=7, timeout_ms=2000)
    app = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))
    admin = client(app, "admin")
    good = admin.post("/api/tests", json={"source": SOURCE}).json()["id"]
    bad = admin.post("/api/tests", json={"source": BROKEN}).json()["id"]
    url = f"/api/tests/{bad}/quarantine"
    assert client(app, "designer").put(url, json={"days": 1, "reason": "deneme gerekçe"}).status_code == 403
    assert admin.put(url, json={"days": 8, "reason": "çok uzun süre"}).status_code == 422
    assert admin.put(url, json={"days": 1, "reason": ""}).status_code == 422
    assert admin.put(url, json={"days": 3, "reason": "servis kararsız"}).status_code == 200
    token = admin.post("/api/agents", json={"name": "p", "kind": "pipeline", "group": "", "team_id": 1}).json()["token"]
    suite = admin.post("/api/suites", json={"name": "s", "test_ids": [good, bad]}).json()["id"]
    admin.post("/api/plans", json={"name": "kapı", "environment_id": 1, "suite_ids": [suite]})
    pipeline = client(app)
    pipeline.headers["Authorization"] = f"Bearer {token}"

    def gate(plan="kapı"):
        batch = pipeline.post("/api/pipeline/runs", json={"plan": plan}).json()["batch_id"]
        while run_one(db, config, tmp_path / "art"):
            pass
        return pipeline.get(f"/api/pipeline/runs/{batch}").json()

    result = gate()
    assert result["ok"] and result["quarantined"] == 1 and result["passed"] == 1
    assert 'failures="0"' in result["junit"] and "karantinada" in result["junit"]
    with db.begin() as session:  # süre dolunca kendiliğinden biter
        session.get(Scenario, bad).quarantine_until = (date.today() - timedelta(days=1)).isoformat()
    result = gate()
    assert not result["ok"] and result["quarantined"] == 0 and 'failures="1"' in result["junit"]
    admin.put(url, json={"days": 3, "reason": "servis kararsız"})
    only = admin.post("/api/suites", json={"name": "yalnız", "test_ids": [bad]}).json()["id"]
    admin.post("/api/plans", json={"name": "yalnız karantina", "environment_id": 1, "suite_ids": [only]})
    result = gate("yalnız karantina")
    assert result["quarantined"] == 1 and not result["ok"]  # gerçek bir geçiş yoksa kapı açılmaz

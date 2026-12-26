"""Koşum geçmişi: süzme, sayfalama ve arama."""
from app.api import planning
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


def test_batch_history_filters_by_plan_and_pages(app, monkeypatch):  # noqa: F811
    designer = client(app, "designer")
    test = designer.post("/api/tests", json={"source": SOURCE}).json()["id"]
    suite = designer.post("/api/suites", json={"name": "Set", "test_ids": [test]}).json()["id"]
    body = {"environment_id": 1, "suite_ids": [suite]}
    night = designer.post("/api/plans", json={"name": "Gece", **body}).json()["id"]
    release = designer.post("/api/plans", json={"name": "Sürüm", **body}).json()["id"]
    for plan in (night, night, night, release):
        assert designer.post(f"/api/plans/{plan}/runs").status_code == 202
    monkeypatch.setattr(planning, "PAGE_SIZE", 2)

    first = designer.get(f"/api/history/batches?plan={night}").json()
    assert (first["total"], first["pages"], len(first["items"])) == (3, 2, 2)
    assert len(designer.get(f"/api/history/batches?plan={night}&page=2").json()["items"]) == 1
    assert designer.get(f"/api/history/batches?plan={night}&page=9").json()["page"] == 2
    assert designer.get("/api/history/batches").json()["total"] == 4
    assert designer.get("/api/history/batches?result=running&days=1").json()["total"] == 4
    assert designer.get("/api/history/batches?result=passed").json()["total"] == 0
    # plan silinse de geçmişi kalır
    designer.delete(f"/api/plans/{release}")
    assert designer.get(f"/api/history/batches?plan={release}").json()["total"] == 1


def test_run_history_searches_by_name_and_code(app):  # noqa: F811
    designer = client(app, "designer")
    test = designer.post("/api/tests", json={"source": SOURCE}).json()["id"]
    designer.post("/api/runs", json={"test_id": test, "environment_id": 1})
    name = designer.get(f"/api/tests/{test}").json()["name"]
    for text in (f"tc-{test:05d}", name.upper(), ""):
        assert designer.get("/api/history/runs", params={"q": text}).json()["total"] == 1, text
    assert designer.get("/api/history/runs?q=yok-boyle-test").json()["total"] == 0
    assert designer.get("/api/history/runs?result=failed").json()["total"] == 0
    assert designer.get("/api/history/runs?result=sacma").status_code == 422


def test_only_admin_deletes_runs_and_it_is_audited(app):  # noqa: F811
    designer, admin = client(app, "designer"), client(app, "admin")
    test = designer.post("/api/tests", json={"source": SOURCE}).json()["id"]
    suite = designer.post("/api/suites", json={"name": "Set", "test_ids": [test]}).json()["id"]
    plan = designer.post("/api/plans", json={"name": "Gece", "environment_id": 1, "suite_ids": [suite]}).json()["id"]
    designer.post(f"/api/plans/{plan}/runs")
    single = designer.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]

    assert designer.delete(f"/api/runs/{single}").status_code == 403
    assert admin.delete(f"/api/runs/{single}").json() == {"deleted": 1}
    assert admin.delete(f"/api/runs/{single}").status_code == 404
    batch = admin.get("/api/history/batches").json()["items"][0]["id"]
    assert admin.delete(f"/api/batches/{batch}").json() == {"deleted": 1}
    assert admin.get("/api/history/runs").json()["total"] == 0
    assert admin.get("/api/history/batches").json()["total"] == 0
    audit = admin.get("/api/audit").json()
    assert audit["intact"] and [e["action"] for e in audit["entries"]].count("run.deleted") == 2

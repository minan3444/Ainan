"""Test kimliği (TC-00001), öncelik ve tür."""
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


def test_code_priority_and_type_are_listed(app):  # noqa: F811
    designer = client(app, "designer")
    first = designer.post("/api/tests", json={"source": SOURCE}).json()["id"]
    second = designer.post("/api/tests", json={"source": "priority: P1\n" + SOURCE}).json()["id"]
    listed = {t["id"]: t for t in designer.get("/api/tests").json()}
    assert listed[first]["code"] == f"TC-{first:05d}"
    assert (listed[first]["priority"], listed[first]["platform"]) == ("P2", "web")
    assert listed[second]["priority"] == "P1"
    assert designer.get(f"/api/tests/{second}").json()["code"] == f"TC-{second:05d}"
    assert designer.post("/api/tests", json={"source": "priority: P0\n" + SOURCE}).status_code == 422


def test_plan_can_run_only_critical_tests(app):  # noqa: F811
    designer = client(app, "designer")
    normal = designer.post("/api/tests", json={"source": SOURCE}).json()["id"]
    critical = designer.post("/api/tests", json={"source": "priority: P1\n" + SOURCE}).json()["id"]
    suite = designer.post("/api/suites", json={"name": "Hepsi", "test_ids": [normal, critical]}).json()["id"]
    plan = designer.post("/api/plans", json={"name": "Kritik", "environment_id": 1, "suite_ids": [suite],
                                             "priorities": "P1"}).json()["id"]
    batch = designer.post(f"/api/plans/{plan}/runs").json()["id"]
    detail = designer.get(f"/api/batches/{batch}").json()
    assert [r["code"] for r in detail["runs"]] == [f"TC-{critical:05d}"]
    assert "yalnız P1" in detail["title"]
    assert f"TC-{critical:05d}" in designer.get(f"/api/batches/{batch}/junit.xml").text
    # her birleşim seçilebilir; önizleme için setin üyeleri verilir
    assert designer.put(f"/api/plans/{plan}", json={"name": "Kritik", "environment_id": 1, "suite_ids": [suite],
                                                    "priorities": "P2,P3"}).status_code == 200
    other = designer.post(f"/api/plans/{plan}/runs").json()["id"]
    assert [r["priority"] for r in designer.get(f"/api/batches/{other}").json()["runs"]] == ["P2"]
    assert designer.get("/api/suites").json()[0]["member_ids"] == [normal, critical]
    assert designer.put(f"/api/plans/{plan}", json={"name": "Kritik", "environment_id": 1, "suite_ids": [suite],
                                                    "priorities": "P4"}).status_code == 422

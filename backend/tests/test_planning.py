"""Set, plan ve toplu koşum testleri."""
from app.adapters.files import load_config
from app.adapters.worker import run_one
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


def source(name, screen, tags):
    return SOURCE.replace("name: ", f"name: {name} #", 1) + f'\nscreen: {screen}\ntags: {tags}\n'


def add(api, name, screen="", tags="[]"):
    response = api.post("/api/tests", json={"source": source(name, screen, tags)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_suite_rules_and_plan_run(app, db, tmp_path):  # noqa: F811
    api = client(app, "designer")
    login = add(api, "Giris", "Login", "[smoke]")
    credit = add(api, "Kredi", "Kredi", "[smoke]")
    other = add(api, "Diger", "Login")
    listed = {t["id"]: t for t in api.get("/api/tests").json()}
    assert listed[login]["screen"] == "Login" and listed[login]["tags"] == ["smoke"]

    def suite(name, **rule):
        return api.post("/api/suites", json={"name": name, **rule}).json()["id"]

    smoke = suite("Smoke", tag="smoke")
    login_screen = suite("Login ekranı", screen="Login")
    suite("Elle", test_ids=[credit])
    suite("Bos")
    counts = {s["name"]: s["count"] for s in api.get("/api/suites").json()}
    assert counts == {"Smoke": 2, "Login ekranı": 2, "Elle": 1, "Bos": 0}

    plan = api.post("/api/plans", json={"name": "Gece", "environment_id": 1,
                                        "suite_ids": [smoke, login_screen]}).json()["id"]
    batch = api.post(f"/api/plans/{plan}/runs").json()["id"]
    while run_one(db, load_config(), tmp_path / "art"):
        pass
    result = api.get(f"/api/batches/{batch}").json()
    assert result["total"] == 3 and result["passed"] == 3, result  # ortak test bir kez koşar
    assert {r["test_id"] for r in result["runs"]} == {login, credit, other}
    add(api, "Yeni", "Login", "[smoke]")  # kural: yeni test sete kendiliğinden girer
    assert {s["name"]: s["count"] for s in api.get("/api/suites").json()}["Smoke"] == 3


def test_planning_guards(app):  # noqa: F811
    designer, viewer = client(app, "designer"), client(app, "viewer")
    body = {"name": "S"}
    suite = designer.post("/api/suites", json=body).json()["id"]
    assert designer.post("/api/suites", json=body).status_code == 422          # aynı ad
    assert designer.put(f"/api/suites/{suite}", json=body).status_code == 200  # kendini güncelle
    assert viewer.post("/api/suites", json={"name": "x"}).status_code == 403
    assert viewer.post(f"/api/suites/{suite}/runs", json={"environment_id": 1}).status_code == 403
    assert designer.post(f"/api/suites/{suite}/runs", json={"environment_id": 1}).status_code == 422
    assert designer.post("/api/suites", json={"name": "y", "test_ids": [99]}).status_code == 404
    assert designer.post("/api/plans", json={"name": "p", "environment_id": 1,
                                             "suite_ids": [99]}).status_code == 404

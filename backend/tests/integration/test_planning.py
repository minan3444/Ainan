"""Set, plan ve toplu koşum testleri."""
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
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


def test_quick_run_creates_set_and_plan_in_one_step(app):  # noqa: F811
    api = client(app, "designer")
    first, second = add(api, "Giris", "Login"), add(api, "Kredi", "Kredi")
    body = {"name": "Hizli", "test_ids": [first], "environment_id": 1}
    response = api.post("/api/quick-runs", json=body)
    assert response.status_code == 202, response.text
    assert api.get(f"/api/batches/{response.json()['id']}").json()["total"] == 1
    plan = api.get("/api/plans").json()[0]
    assert plan["name"] == "Hizli" and plan["environment_id"] == 1

    # var olan plana eklenir: plan kalır, set sayısı artar ve iki set birlikte koşar
    again = api.post("/api/quick-runs", json={**body, "name": "Ikinci", "test_ids": [second], "plan_id": plan["id"]})
    assert api.get(f"/api/batches/{again.json()['id']}").json()["total"] == 2
    assert len(api.get("/api/plans").json()) == 1 and len(api.get("/api/plans").json()[0]["suite_ids"]) == 2


def test_quick_run_leaves_nothing_behind_on_error(app):  # noqa: F811
    api = client(app, "designer")
    test = add(api, "Giris", "Login")
    api.post("/api/plans", json={"name": "Var", "environment_id": 1,
                                 "suite_ids": [api.post("/api/suites", json={"name": "Eski"}).json()["id"]]})
    # plan adı çakışır: set de oluşmamalı
    response = api.post("/api/quick-runs", json={"name": "Var", "test_ids": [test], "environment_id": 1})
    assert response.status_code == 422
    assert [s["name"] for s in api.get("/api/suites").json()] == ["Eski"]
    assert client(app, "runner").post("/api/quick-runs", json={
        "name": "x", "test_ids": [test], "environment_id": 1}).status_code == 403


def test_same_screen_name_stays_inside_its_project(app):  # noqa: F811
    api = client(app, "designer")
    ids = {}
    for project in ("Mobil", "Web"):
        ids[project] = api.post("/api/tests", json={"source": source(project, "Giriş", "[]"), "project": project}).json()["id"]
    products = {p["name"]: p for p in api.get("/api/projects").json()}
    assert products["Web"]["defined"] == ["Giriş"]  # testte yazılan ekran projenin listesine girer
    body = {"name": "Web girişi", "screen": "Giriş", "product_id": products["Web"]["id"]}
    assert api.post("/api/suites", json=body).status_code == 201
    assert api.get("/api/suites").json()[0]["member_ids"] == [ids["Web"]]
    shown = api.get("/api/dashboard?screen=Web / Giriş").json()
    assert shown["tests"] == 1 and shown["screen_names"] == ["Mobil / Giriş", "Web / Giriş"]
    # proje silinince kural kalkar; öbür projenin aynı adlı ekranına genişlemez
    assert api.delete(f"/api/projects/{products['Web']['id']}").status_code == 200
    assert api.get("/api/suites").json()[0]["member_ids"] == []

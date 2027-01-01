"""Ekip ayrımı: bir ekip diğerinin hiçbir kaydını göremez veya değiştiremez."""
import pytest

from app.adapters.access import security
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from test_platform import PASSWORD, SOURCE, app, client, db  # noqa: F401  (fixtures)

GOTO = {"action": "goto", "url": "{{base_url}}"}


@pytest.fixture
def teams(app, db):  # noqa: F811
    """İki ekip, her birinde bir tasarımcı ve bir senaryo, blok, set, plan, koşum."""
    admin = client(app, "admin")
    second = admin.post("/api/teams", json={"name": "Kredi"}).json()["id"]
    made = {}
    for name, team in (("kart", 1), ("kredi", second)):
        with db.begin() as session:
            security.create_user(session, name, PASSWORD, "designer", teams=[team])
        api = client(app)
        api.post("/api/login", json={"username": name, "password": PASSWORD})
        test = api.post("/api/tests", json={"source": SOURCE}).json()["id"]
        block = api.post("/api/blocks", json={"name": f"blok-{name}", "steps": [GOTO]}).json()["id"]
        suite = api.post("/api/suites", json={"name": f"set-{name}", "test_ids": [test]}).json()["id"]
        plan = api.post("/api/plans", json={"name": f"plan-{name}", "environment_id": 1,
                                            "suite_ids": [suite]}).json()["id"]
        batch = api.post(f"/api/suites/{suite}/runs", json={"environment_id": 1}).json()["id"]
        made[name] = {"api": api, "team": team, "test": test, "block": block, "suite": suite,
                      "plan": plan, "batch": batch}
    return admin, made


def test_each_team_sees_only_its_own(teams, db, tmp_path):  # noqa: F811
    _, made = teams
    while run_one(db, load_config(), tmp_path / "art"):
        pass
    mine, other = made["kart"], made["kredi"]
    api = mine["api"]
    for path, key in (("tests", "test"), ("blocks", "block"), ("suites", "suite"),
                      ("plans", "plan"), ("batches", "batch")):
        assert [item["id"] for item in api.get(f"/api/{path}").json()] == [mine[key]], path
    dashboard = api.get("/api/dashboard").json()
    assert (dashboard["tests"], dashboard["runs"], len(dashboard["recent"])) == (1, 1, 1)
    seen = {item["test_id"] for key in ("top_failing", "flaky", "slowest") for item in dashboard[key]}
    assert seen <= {mine["test"]} and len(dashboard["screens"]) == 1
    foreign = other["api"].get(f"/api/batches/{other['batch']}").json()["runs"][0]["id"]
    for path in (f"tests/{other['test']}", f"runs/{foreign}", f"batches/{other['batch']}",
                 f"batches/{other['batch']}/junit.xml", f"runs/{foreign}/steps/1/screenshot"):
        assert api.get(f"/api/{path}").status_code == 404, path


def test_cannot_touch_other_team(teams):
    _, made = teams
    api, other = made["kart"]["api"], made["kredi"]
    assert api.put(f"/api/tests/{other['test']}", json={"source": SOURCE}).status_code == 404
    assert api.post("/api/runs", json={"test_id": other["test"], "environment_id": 1}).status_code == 404
    assert api.post(f"/api/plans/{other['plan']}/runs").status_code == 404
    assert api.put(f"/api/blocks/{other['block']}", json={"name": "x", "steps": [GOTO]}).status_code == 404
    stolen = {"name": "s2", "test_ids": [other["test"]]}
    assert api.post("/api/suites", json=stolen).status_code == 404
    uses = ('{"name": "u", "steps": [{"action": "use", "value": "blok-kredi"},'
            ' {"action": "assert_visible", "target": {"label": "Şifre"}}]}')
    assert api.post("/api/tests", json={"source": uses}).status_code == 422
    # adlar ekip içinde tekildir: başka ekibin adı kullanılabilir, kendi ekibinde yinelenemez
    for path, body in (("blocks", {"name": "blok-kredi", "steps": [GOTO]}),
                       ("suites", {"name": "set-kredi"}),
                       ("plans", {"name": "plan-kredi", "environment_id": 1,
                                  "suite_ids": [made["kart"]["suite"]]})):
        assert api.post(f"/api/{path}", json=body).status_code == 201, path
        assert api.post(f"/api/{path}", json=body).status_code == 422, path
    assert api.get("/api/tests", headers={"X-Project": str(other["team"])}).json()[0]["id"] == made["kart"]["test"]


def test_admin_sees_all_or_selected_team(teams):
    admin, made = teams
    assert len(admin.get("/api/tests").json()) == 2
    only = admin.get("/api/tests", headers={"X-Project": str(made["kredi"]["team"])}).json()
    assert [t["id"] for t in only] == [made["kredi"]["test"]]
    assert admin.post("/api/tests", json={"source": SOURCE}).status_code == 422  # ekip seçilmedi
    created = admin.post("/api/tests", json={"source": SOURCE}, headers={"X-Project": "1"})
    assert created.status_code == 201


def test_membership_controls_access(teams):
    admin, made = teams
    users = {u["username"]: u for u in admin.get("/api/users").json()}
    both = {"role": "designer", "active": True, "team_ids": [1, made["kredi"]["team"]]}
    assert admin.put(f"/api/users/{users['kart']['id']}", json=both).status_code == 200
    assert client_again(made, "kart").status_code == 401  # yetki değişince oturum kapandı
    assert made["kredi"]["api"].post("/api/teams", json={"name": "x"}).status_code == 403
    assert [t["name"] for t in made["kredi"]["api"].get("/api/me").json()["teams"]] == ["Kredi"]


def client_again(made, name):
    return made[name]["api"].get("/api/me")


def test_suites_and_plans_can_be_deleted_within_the_team(teams):
    _, made = teams
    mine, other = made["kart"], made["kredi"]
    api = mine["api"]
    assert api.delete(f"/api/plans/{other['plan']}").status_code == 404
    assert api.delete(f"/api/suites/{other['suite']}").status_code == 404
    refused = api.delete(f"/api/suites/{mine['suite']}")
    assert refused.status_code == 422 and "plan-kart" in refused.json()["detail"]
    assert api.delete(f"/api/plans/{mine['plan']}").status_code == 200
    assert api.delete(f"/api/suites/{mine['suite']}").status_code == 200
    assert api.get("/api/suites").json() == [] and api.get("/api/plans").json() == []
    assert [b["id"] for b in api.get("/api/batches").json()] == [mine["batch"]]  # geçmiş kalır
    assert api.get("/api/tests").json()[0]["team_id"] == mine["team"]


def test_all_teams_view_takes_the_team_from_the_chosen_project(teams, app):  # noqa: F811
    admin, made = teams
    body = {"source": SOURCE, "project": "Yalnız Kredide"}
    assert made["kredi"]["api"].post("/api/tests", json=body).status_code == 201  # proje Kredi ekibinde açılır
    saved = admin.post("/api/tests", json=body)  # "Tüm ekiplerim": ekip seçilmemiş
    assert saved.status_code == 201
    assert made["kredi"]["api"].get(f"/api/tests/{saved.json()['id']}").status_code == 200
    assert made["kart"]["api"].get(f"/api/tests/{saved.json()['id']}").status_code == 404
    assert admin.post("/api/tests", json={"source": SOURCE}).status_code == 422  # proje de yoksa ekip sorulur

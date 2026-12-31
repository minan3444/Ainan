"""Projenin ortam başına adresi: koşum ve kayıt o adresi kullanır; yoksa ortamın adresi."""
from sqlalchemy import select

from app.adapters.persistence import repository
from app.adapters.persistence.db import Run
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)

OWN = "https://kredi.ornek/"


def _address(db, project):  # noqa: F811
    """Projenin son koşumuna verilecek base_url."""
    with db.begin() as session:
        for run in session.scalars(select(Run).order_by(Run.created_at.desc())):
            if run.version.test.product.name == project:
                return repository.variables_of(run, {})["base_url"]


def test_run_uses_the_project_address_of_the_chosen_environment(app, db):  # noqa: F811
    api = client(app, "admin")
    (demo,) = api.get("/api/environments").json()
    second = api.post("/api/environments", json={"name": "On", "variables": demo["variables"]}).json()["id"]
    assert api.post("/api/projects", json={"name": "Kredi", "team_id": 1,
                                           "addresses": {demo["id"]: f" {OWN} "}}).status_code == 201
    test = api.post("/api/tests", json={"source": SOURCE, "project": "Kredi"}).json()["id"]
    for environment, expected in ((demo["id"], OWN), (second, demo["variables"]["base_url"])):
        assert api.post("/api/runs", json={"test_id": test, "environment_id": environment}).status_code == 202
        with db.begin() as session:
            run = session.scalars(select(Run).where(Run.environment_id == environment)).one()
            assert repository.variables_of(run, {})["base_url"] == expected
    assert _address(db, "Kredi")

    (project,) = api.get("/api/projects").json()
    url = f"/api/projects/{project['id']}"
    assert api.put(url, json={"name": "Kredi"}).status_code == 200  # adres gönderilmezse korunur
    assert api.get("/api/projects").json()[0]["addresses"] == {str(demo["id"]): OWN}
    for bad in ({demo["id"]: "javascript:alert(1)"}, {999: OWN}):
        assert api.put(url, json={"name": "Kredi", "addresses": bad}).status_code == 422
    assert api.put(url, json={"name": "Kredi", "addresses": {demo["id"]: ""}}).status_code == 200
    assert api.get("/api/projects").json()[0]["addresses"] == {}


def test_deleted_environment_leaves_no_address(app):  # noqa: F811
    api = client(app, "admin")
    spare = api.post("/api/environments", json={"name": "Gecici", "variables": {"base_url": OWN}}).json()["id"]
    api.post("/api/projects", json={"name": "Kredi", "team_id": 1, "addresses": {spare: OWN}})
    assert api.delete(f"/api/environments/{spare}").status_code == 200
    assert api.get("/api/projects").json()[0]["addresses"] == {}


def test_recording_and_drafts_follow_the_project_address(app):  # noqa: F811
    api = client(app, "admin")
    environment = api.get("/api/environments").json()[0]["id"]
    project = api.post("/api/projects", json={"name": "Kredi", "team_id": 1,
                                              "addresses": {environment: OWN}}).json()["id"]
    body = {"url": "{{base_url}}", "environment_id": environment, "project_id": project}
    refused = api.post("/api/record/web", json=body)  # proje adresi izin listesinde değil
    assert refused.status_code == 422 and "izin listesinde" in refused.json()["detail"]
    missing = api.post("/api/record/web", json={**body, "project_id": 999})
    assert missing.status_code == 404
    checked = api.post("/api/drafts/check", json={"source": SOURCE, "environment_id": environment, "project_id": 999})
    assert checked.status_code == 404


def test_only_an_admin_changes_addresses(app):  # noqa: F811
    admin, designer = client(app, "admin"), client(app, "designer")
    environment = admin.get("/api/environments").json()[0]["id"]
    body = {"name": "Kredi", "team_id": 1, "addresses": {environment: OWN}}
    assert designer.post("/api/projects", json=body).status_code == 403
    project = admin.post("/api/projects", json=body).json()["id"]
    url = f"/api/projects/{project}"
    assert designer.put(url, json={"name": "Kredi", "addresses": {}}).status_code == 403
    assert designer.put(url, json={"name": "Kredi 2", "screens": ["Taksit"]}).status_code == 200
    assert admin.get("/api/projects").json()[0]["addresses"] == {str(environment): OWN}

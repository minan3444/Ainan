"""Veriyle koşum, JUnit raporu, zamanlama ve pipeline komutu."""
import dataclasses
from datetime import datetime
from xml.etree import ElementTree

from app.adapters.persistence import planning
from app.adapters.persistence.db import Plan
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from app.cli import main
from test_platform import app, client, db  # noqa: F401  (fixtures)
from sqlalchemy import select
from app.adapters.persistence.db import TestVersion

SOURCE = """name: veriyle
screen: Giriş
data:
  - {aranan: Giriş}
  - {aranan: Olmayan}
steps:
  - {action: goto, url: "{{base_url}}"}
  - {action: assert_visible, target: {role: button, name: "{{aranan}}"}}
"""


def make_plan(api, **extra):
    test_id = api.post("/api/tests", json={"source": SOURCE}).json()["id"]
    suite = api.post("/api/suites", json={"name": "s", "test_ids": [test_id]}).json()["id"]
    body = {"name": "gece", "environment_id": 1, "suite_ids": [suite], **extra}
    return test_id, api.post("/api/plans", json=body)


def drain(db, tmp_path):  # noqa: F811
    while run_one(db, load_config(), tmp_path / "art"):
        pass


def test_each_data_row_is_a_run_and_junit_reports_it(app, db, tmp_path):  # noqa: F811
    api = client(app, "admin")
    test_id, _ = make_plan(api)
    batch = api.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["batch_id"]
    drain(db, tmp_path)
    detail = api.get(f"/api/batches/{batch}").json()
    assert (detail["passed"], detail["failed"]) == (1, 1), detail
    assert sorted(r["row"] for r in detail["runs"]) == [1, 2]
    reply = api.get(f"/api/batches/{batch}/junit.xml")
    suite = ElementTree.fromstring(reply.text)
    assert reply.headers["content-type"].startswith("application/xml")
    assert (suite.get("tests"), suite.get("failures")) == ("2", "1")
    assert "Olmayan" in suite.find("testcase/failure").get("message")


def test_data_rules(app):  # noqa: F811
    api = client(app, "designer")
    uneven = SOURCE.replace("{aranan: Olmayan}", "{baska: x}")
    assert api.post("/api/tests", json={"source": uneven}).status_code == 422
    reserved = SOURCE.replace("aranan: Olmayan", "base_url: x").replace("aranan: Giriş}", "base_url: y}")
    assert api.post("/api/tests", json={"source": reserved}).status_code == 422


def test_schedule_runs_once_a_day(app, db):  # noqa: F811
    api = client(app, "admin")
    _, reply = make_plan(api, run_time="02:00", run_days=[0, 1, 2, 3, 4, 5, 6])
    assert reply.status_code == 201
    with db.begin() as session:
        session.get(Plan, reply.json()["id"]).last_scheduled = None
    tick = lambda moment: planning.run_due(db, moment)
    assert tick(datetime(2030, 1, 7, 1, 59)) == 0   # saat gelmedi
    assert tick(datetime(2030, 1, 7, 2, 0)) == 1
    assert tick(datetime(2030, 1, 7, 23, 0)) == 0   # aynı gün ikinci kez yok
    assert tick(datetime(2030, 1, 8, 2, 30)) == 1
    assert len(api.get("/api/batches").json()) == 2
    assert api.get("/api/plans").json()[0]["run_time"] == "02:00"


def test_schedule_validation(app):  # noqa: F811
    api = client(app, "designer")
    assert make_plan(api, run_time="25:00", run_days=[0])[1].status_code == 422
    assert api.post("/api/plans", json={"name": "x", "environment_id": 1, "suite_ids": [1],
                                        "run_time": "02:00", "run_days": []}).status_code == 422


def test_dashboard_groups_by_screen(app, db, tmp_path):  # noqa: F811
    api = client(app, "admin")
    test_id, _ = make_plan(api)
    api.post("/api/runs", json={"test_id": test_id, "environment_id": 1})
    drain(db, tmp_path)
    assert api.get("/api/dashboard").json()["screens"] == [{"screen": "Giriş", "passed": 1, "failed": 1}]


def test_plan_command_for_pipelines(app, db, tmp_path, monkeypatch, capsys):  # noqa: F811
    make_plan(client(app, "designer"))
    monkeypatch.setenv("DATABASE_URL", db.kw["bind"].url.render_as_string(hide_password=False))
    monkeypatch.setattr("app.cli.common.ROOT", tmp_path)
    report = tmp_path / "junit.xml"
    (tmp_path / "backend/tests/fixtures").mkdir(parents=True)
    assert main(["plan", "gece", "--junit", str(report)]) == 1  # bir satır bilerek kalıyor
    assert ElementTree.parse(report).getroot().get("tests") == "2"
    assert "1/2 koşum geçti" in capsys.readouterr().out
    assert main(["plan", "yok"]) == 2


def test_skipped_scenario_fails_the_pipeline(app, db, tmp_path, monkeypatch, capsys):  # noqa: F811
    api = client(app, "designer")
    good = SOURCE.replace("aranan: Olmayan", "aranan: Giriş")  # iki veri satırı da geçer
    ok = api.post("/api/tests", json={"source": good}).json()["id"]
    pending = api.post("/api/tests", json={"source": good.replace("name: ", "name: Onaysız ", 1)}).json()["id"]
    suite = api.post("/api/suites", json={"name": "s", "test_ids": [ok, pending]}).json()["id"]
    api.post("/api/plans", json={"name": "gece", "environment_id": 1, "suite_ids": [suite]})
    with db.begin() as session:  # yalnız birinci test onaylı
        for version in session.scalars(select(TestVersion).where(TestVersion.test_id == ok)):
            version.approved_by, version.approved_source = "admin", version.source
    four_eyes = dataclasses.replace(load_config(), four_eyes=True)
    monkeypatch.setattr("app.cli.common.load_config", lambda: four_eyes)
    monkeypatch.setenv("DATABASE_URL", db.kw["bind"].url.render_as_string(hide_password=False))
    monkeypatch.setattr("app.cli.common.ROOT", tmp_path)
    (tmp_path / "backend/tests/fixtures").mkdir(parents=True)
    report = tmp_path / "junit.xml"
    assert main(["plan", "gece", "--junit", str(report)]) == 1
    out = capsys.readouterr().out
    assert "2/2 koşum geçti" in out and "koşulmadı: Onaysız" in out
    xml = ElementTree.parse(report).getroot()
    assert (xml.get("tests"), xml.get("failures")) == ("3", "1")

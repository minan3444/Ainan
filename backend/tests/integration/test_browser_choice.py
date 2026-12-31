"""Tarayıcı seçimi: koşum > ortam > makine; iş yalnız o tarayıcının kurulu olduğu makineye gider."""
import os
from types import SimpleNamespace

from sqlalchemy import select

from app.adapters.ops.config import load_config
from app.adapters.persistence import repository
from app.adapters.persistence.db import Agent
from app.adapters.running import browsers
from app.adapters.running.runners.web import WebRunner
from test_data_reports import make_plan
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


def queued(db, admin, **body):  # noqa: F811
    test_id = admin.get("/api/tests").json()[0]["id"]
    reply = admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1, **body}).json()
    path = f"/api/batches/{reply['batch_id']}" if reply["batch_id"] else f"/api/runs/{reply['id']}"
    detail = admin.get(path).json()
    return (detail["runs"] if reply["batch_id"] else [detail])


def test_choice_reaches_only_machines_with_that_browser(app, db):  # noqa: F811
    admin = client(app, "admin")
    make_plan(admin)
    runs = queued(db, admin, browser="msedge")
    assert {r["browser"] for r in runs} == {"msedge"}
    with db.begin() as session:
        assert repository.claim_next(session, browsers=["chrome"]) is None
        run = repository.claim_next(session, browsers=["chrome", "msedge"])
        assert repository.variables_of(run, {"browser": "firefox"})["browser"] == "msedge"
        run.browser = None
        assert "browser" not in repository.variables_of(run, {"browser": "chrome"})
        assert repository.variables_of(run, {"browser": "firefox"})["browser"] == "firefox"
    assert admin.post("/api/runs", json={"test_id": 1, "environment_id": 1, "browser": "opera"}).status_code == 422


def test_environment_browser_is_used_unless_run_chooses(app, db):  # noqa: F811
    admin = client(app, "admin")
    make_plan(admin)
    env = admin.get("/api/environments").json()[0]
    reply = admin.put(f"/api/environments/{env['id']}",
                      json={**{k: env[k] for k in env if k != "id"}, "variables": {**env["variables"], "browser": "chrome"}})
    assert reply.status_code == 200, reply.text
    assert {r["browser"] for r in queued(db, admin)} == {"chrome"}
    assert "msedge" in {r["browser"] for r in queued(db, admin, browser="msedge")}


def test_plan_browser_is_used_unless_run_chooses(app, db):  # noqa: F811
    admin = client(app, "admin")
    make_plan(admin)
    plan = admin.get("/api/plans").json()[0]
    body = {k: plan[k] for k in ("name", "environment_id", "suite_ids", "run_time", "run_days", "target", "priorities")}
    assert admin.put(f"/api/plans/{plan['id']}", json={**body, "browser": "msedge"}).status_code == 200
    assert admin.get("/api/plans").json()[0]["browser"] == "msedge"
    batch = admin.post(f"/api/plans/{plan['id']}/runs").json()["id"]
    assert {r["browser"] for r in admin.get(f"/api/batches/{batch}").json()["runs"]} == {"msedge"}


def test_runner_opens_branded_browser_and_machine_lists_it(tmp_path, monkeypatch):
    config = load_config()
    runner = WebRunner(SimpleNamespace(**{**config.__dict__, "variables": {"browser": "chrome"}}), tmp_path)
    assert (runner.engine, runner.channel) == ("chromium", "chrome")
    if os.name == "nt":  # her sistem kendi arama yoluyla denenir: Linux'ta Windows yolu taklit edilemez
        chrome = tmp_path / browsers._WINDOWS["chrome"]
        chrome.parent.mkdir(parents=True)
        chrome.write_text("x")
        for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            monkeypatch.setenv(key, str(tmp_path))
    else:
        monkeypatch.setattr(browsers.shutil, "which", lambda name: name if name == "google-chrome" else None)
    assert browsers.installed() == ["chrome"]


def test_warning_when_no_machine_has_the_browser(app, db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(browsers, "installed", lambda: ["chrome"])
    admin = client(app, "admin")
    make_plan(admin)

    def warning(browser):
        test_id = admin.get("/api/tests").json()[0]["id"]
        reply = admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1, "browser": browser}).json()
        path = f"/api/batches/{reply['batch_id']}" if reply["batch_id"] else f"/api/runs/{reply['id']}"
        return admin.get(path).json()["browser_warning"]

    assert warning("chrome") == ""   # sunucunun kendisinde var
    assert "Edge kurulu olduğunu" in warning("msedge")
    single = admin.post("/api/tests", json={"source": SOURCE.replace("name: ", "name: Tek ", 1)}).json()["id"]
    run_id = admin.post("/api/runs", json={"test_id": single, "environment_id": 1, "browser": "msedge"}).json()["id"]
    assert "Edge" in admin.get(f"/api/runs/{run_id}").json()["browser_warning"]
    token = admin.post("/api/agents", json={"name": "vm1", "kind": "agent"}).json()["token"]
    admin.post("/api/agent/poll", json={"browsers": []}, headers={"authorization": f"Bearer {token}", "x-requested-with": "tap"})
    assert "Edge" in warning("msedge")
    with db.begin() as session:
        session.scalar(select(Agent).where(Agent.name == "vm1")).platforms = "web,msedge"
    assert warning("msedge") == ""

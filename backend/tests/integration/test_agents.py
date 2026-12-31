"""Uzak ajan ve pipeline kapısı: gerçek HTTP yerine test istemcisi, tarayıcı gerçek."""
import pytest

from app.adapters.running import agent as agent_client
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from test_data_reports import SOURCE, make_plan
from test_platform import app, client, db  # noqa: F401  (fixtures)


def remote(app, token):  # noqa: F811
    api = client(app)
    api.headers["Authorization"] = f"Bearer {token}"
    return api


def register(admin, name, **extra):
    reply = admin.post("/api/agents", json={"name": name, "kind": "agent", **extra})
    assert reply.status_code == 201, reply.text
    return reply.json()


def queue(admin, **extra):
    test = admin.post("/api/tests", json={"source": SOURCE}).json()["id"]
    reply = admin.post("/api/runs", json={"test_id": test, "environment_id": 1, **extra})
    assert reply.status_code == 202, reply.text
    return reply.json()["batch_id"]


def test_agent_runs_the_job_and_uploads_results(app, db, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    machine = register(admin, "vm1", group="ofis")
    batch = queue(admin, target="ofis")
    assert not run_one(db, load_config(), tmp_path / "server")  # hedefli iş sunucuda koşmaz
    api = remote(app, machine["token"])
    while agent_client.run_next(api, load_config(), tmp_path / "agent"):
        pass
    detail = admin.get(f"/api/batches/{batch}").json()
    assert (detail["passed"], detail["failed"]) == (1, 1), detail
    failed = next(r for r in detail["runs"] if r["status"] == "failed")
    steps = admin.get(f"/api/runs/{failed['id']}").json()["steps"]
    number = next(s["number"] for s in steps if s["screenshot"])
    shot = admin.get(f"/api/runs/{failed['id']}/steps/{number}/screenshot")
    assert shot.status_code == 200 and shot.content.startswith(b"\x89PNG")
    assert not any((tmp_path / "agent").iterdir())              # ajanda görüntü kalmaz
    assert admin.get("/api/agents").json()[0]["last_seen"]


def test_agent_only_touches_its_own_jobs(app):  # noqa: F811
    admin = client(app, "admin")
    first, second = register(admin, "vm1"), register(admin, "vm2")
    queue(admin, target="vm1")
    assert remote(app, second["token"]).post("/api/agent/poll").json()["job"] is None
    job = remote(app, first["token"]).post("/api/agent/poll").json()["job"]
    other = remote(app, second["token"])
    done = {"status": "passed"}
    assert other.post(f"/api/agent/jobs/{job['id']}/finish", json=done).status_code == 404
    mine = remote(app, first["token"])
    step = {"number": 1, "description": "x", "passed": True, "image": "bm90IGEgcG5n"}
    assert mine.post(f"/api/agent/jobs/{job['id']}/steps", json=step).status_code == 422
    assert mine.post(f"/api/agent/jobs/{job['id']}/finish", json=done).status_code == 200
    assert mine.post(f"/api/agent/jobs/{job['id']}/finish", json=done).status_code == 404


def test_keys_are_checked(app, db):  # noqa: F811
    admin = client(app, "admin")
    machine = register(admin, "vm1")
    assert machine["token"] not in admin.get("/api/agents").text  # anahtar geri okunamaz
    assert remote(app, "yanlis").post("/api/agent/poll").status_code == 401
    assert client(app).post("/api/agent/poll").status_code == 401
    # ajan anahtarı pipeline veya arayüz için geçmez
    assert remote(app, machine["token"]).get("/api/tests").status_code == 401
    assert remote(app, machine["token"]).post("/api/pipeline/runs", json={"plan": "x"}).status_code == 401
    off = {"group": "", "active": False}
    assert admin.put(f"/api/agents/{machine['id']}", json=off).status_code == 200
    assert remote(app, machine["token"]).post("/api/agent/poll").status_code == 401
    assert client(app, "designer").get("/api/agents").status_code == 403
    assert admin.post("/api/runs", json={"test_id": 1, "environment_id": 1,
                                         "target": "yok"}).status_code in (404, 422)


def test_pipeline_key_gates_the_build(app, db, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    make_plan(admin)
    key = admin.post("/api/agents", json={"name": "azure", "kind": "pipeline", "team_id": 1}).json()
    api = remote(app, key["token"])
    assert api.post("/api/pipeline/runs", json={"plan": "yok"}).status_code == 404
    batch = api.post("/api/pipeline/runs", json={"plan": "gece"}).json()["batch_id"]
    assert api.get(f"/api/pipeline/runs/{batch}").json()["done"] is False
    while run_one(db, load_config(), tmp_path / "art"):
        pass
    result = api.get(f"/api/pipeline/runs/{batch}").json()
    assert result["done"] and result["ok"] is False and result["passed"] == 1
    assert "<testsuite" in result["junit"]
    other = admin.post("/api/teams", json={"name": "Kredi"}).json()["id"]
    stranger = admin.post("/api/agents", json={"name": "b", "kind": "pipeline", "team_id": other}).json()
    foreign = remote(app, stranger["token"])
    assert foreign.post("/api/pipeline/runs", json={"plan": "gece"}).status_code == 404
    assert foreign.get(f"/api/pipeline/runs/{batch}").status_code == 404


@pytest.mark.parametrize("server", ["http://merkez.kurum", "ftp://x", "merkez"])
def test_agent_refuses_unencrypted_server(server):
    with pytest.raises(ValueError, match="https"):
        agent_client.client(server, "t")


def test_server_refuses_network_without_tls(capsys):
    from app.cli import serve
    assert serve(8000, "0.0.0.0") == 2 and "HTTPS" in capsys.readouterr().err

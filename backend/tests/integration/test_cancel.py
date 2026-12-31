"""Koşum durdurma ve iptal: sıradaki hemen iptal olur, süren koşum adım bitince durur."""
import threading
import time

import pytest

from app.adapters.running import agent as agent_client, execution
from app.adapters.running.worker import run_one
from app.adapters.ops.config import load_config
from app.adapters.persistence.db import Run, now
from app.application.run_test import Cancelled, run_test
from app.domain.model import Step, StepResult, TestCase
from test_agents import queue, register, remote
from test_data_reports import make_plan
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


class Passing:
    def __init__(self):
        self.ran = []

    def execute(self, number, step):
        self.ran.append(number)
        return StepResult(number=number, description=step.action, passed=True)


def steps(count):
    return [Step(action="goto", url="http://a.local") for _ in range(count)]


def test_stop_skips_remaining_steps_but_runs_teardown():
    runner = Passing()
    case = TestCase(name="t", steps=steps(2) + [Step(action="assert_url", value="a")], teardown=steps(2))
    with pytest.raises(Cancelled):
        run_test(case, runner, lambda result: True)  # temizlikte de "dur" gelir; yine çalışır
    assert runner.ran == [1, 4, 5]


def start(admin):
    test = admin.post("/api/tests", json={"source": SOURCE}).json()["id"]
    return lambda: admin.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]


def test_queued_run_is_cancelled_and_never_runs(app, db, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    job = start(admin)()
    assert client(app, "viewer").post(f"/api/runs/{job}/cancel").status_code == 403
    assert admin.post(f"/api/runs/{job}/cancel").json() == {"cancelled": 1}
    assert not run_one(db, load_config(), tmp_path / "art")
    detail = admin.get(f"/api/runs/{job}").json()
    assert detail["status"] == "cancelled" and "iptal edildi" in detail["error"] and not detail["steps"]
    assert admin.post(f"/api/runs/{job}/cancel").status_code == 422  # bitmiş koşuma dokunulmaz


def test_running_run_stops_after_current_step(app, db, tmp_path, monkeypatch):  # noqa: F811
    admin = client(app, "admin")
    job = start(admin)()
    seen = []

    class Pressed(Passing):
        """İlk adım sürerken kullanıcı "durdur"a basar."""
        learned = {}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def execute(self, number, step):
            if number == 1:
                assert admin.post(f"/api/runs/{job}/cancel").status_code == 200
                seen.append(admin.get(f"/api/runs/{job}").json()["status"])
                assert admin.delete(f"/api/runs/{job}").status_code == 422  # durmadan silinemez
            return super().execute(number, step)

    runner = Pressed()
    monkeypatch.setattr(execution, "open_runner", lambda *a, **k: runner)
    assert run_one(db, load_config(), tmp_path / "art")
    detail = admin.get(f"/api/runs/{job}").json()
    assert seen == ["cancelling"] and detail["status"] == "cancelled" and runner.ran == [1]
    assert "iptal edildi" in detail["error"]
    assert not run_one(db, load_config(), tmp_path / "art")  # yeniden kuyruğa girmez


def test_agent_is_told_to_stop(app, db, tmp_path, monkeypatch):  # noqa: F811
    """Gerçek ajan kodu: "dur" bilgisi adım cevabıyla gelir."""
    admin = client(app, "admin")
    machine = register(admin, "vm1")
    batch = queue(admin, target="vm1")

    class Pressed(Passing):
        learned = {}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def execute(self, number, step):
            if number == 1:
                assert admin.post(f"/api/batches/{batch}/cancel").status_code == 200
            return super().execute(number, step)

    runner = Pressed()
    monkeypatch.setattr(execution, "open_runner", lambda *a, **k: runner)
    api = remote(app, machine["token"])
    assert agent_client.run_next(api, load_config(), tmp_path / "agent")
    assert not agent_client.run_next(api, load_config(), tmp_path / "agent")
    detail = admin.get(f"/api/batches/{batch}").json()
    assert runner.ran == [1] and detail["cancelled"] == detail["total"] and detail["running"] == 0, detail


def test_cancelled_batch_does_not_pass_the_pipeline(app, db):  # noqa: F811
    admin = client(app, "admin")
    make_plan(admin)
    key = admin.post("/api/agents", json={"name": "azure", "kind": "pipeline", "team_id": 1}).json()
    api = remote(app, key["token"])
    batch = api.post("/api/pipeline/runs", json={"plan": "gece"}).json()["batch_id"]
    total = admin.get(f"/api/batches/{batch}").json()["total"]
    assert admin.post(f"/api/batches/{batch}/cancel").json() == {"cancelled": total}
    result = api.get(f"/api/pipeline/runs/{batch}").json()
    assert result["done"] and result["ok"] is False
    assert f'errors="{total}"' in result["junit"] and "iptal edildi" in result["junit"]
    history = lambda wanted: admin.get(f"/api/history/batches?result={wanted}").json()["total"]
    assert (history("cancelled"), history("passed"), history("running")) == (1, 0, 0)
    assert admin.get("/api/dashboard").json()["runs"] == 0  # iptal, sonuç istatistiğine girmez


def test_stopping_run_whose_machine_is_lost_ends_as_cancelled(app, db, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    machine = register(admin, "vm1")
    queue(admin, target="vm1")
    job = remote(app, machine["token"]).post("/api/agent/poll").json()["job"]["id"]
    assert admin.post(f"/api/runs/{job}/cancel").status_code == 200
    with db.begin() as session:
        session.get(Run, job).lease_until = now()  # makine kapandı: kira doldu
    run_one(db, load_config(), tmp_path / "art")
    assert admin.get(f"/api/runs/{job}").json()["status"] == "cancelled"


def test_real_browser_stops_in_the_middle(app, db, tmp_path):  # noqa: F811
    """Gerçek tarayıcı, ayrı iş parçacığı: koşum sürerken iptal edilir."""
    admin = client(app, "admin")
    waits = "".join('  - action: wait\n    value: "1"\n' for _ in range(20))
    source = SOURCE.replace("steps:\n", "steps:\n" + waits)
    test = admin.post("/api/tests", json={"source": source}).json()["id"]
    job = admin.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]
    worker = threading.Thread(target=run_one, args=(db, load_config(), tmp_path / "art"))
    worker.start()
    deadline = time.monotonic() + 30
    while not admin.get(f"/api/runs/{job}").json()["steps"]:  # ilk adım bitsin
        assert time.monotonic() < deadline
        time.sleep(0.2)
    pressed = time.monotonic()
    assert admin.post(f"/api/runs/{job}/cancel").status_code == 200
    worker.join(30)
    detail = admin.get(f"/api/runs/{job}").json()
    assert not worker.is_alive() and time.monotonic() - pressed < 8
    assert detail["status"] == "cancelled" and 0 < len(detail["steps"]) < 10, detail

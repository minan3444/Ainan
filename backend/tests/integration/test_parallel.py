"""Sunucuda paralel koşum: iki iş aynı anda ilerler, her biri bir kez koşar."""
import dataclasses
import threading
import time

from sqlalchemy import select

from app.adapters.persistence.db import Run
from app.adapters.ops.config import load_config
from app.adapters.running.worker import start_workers
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)

# Olmayan isteğe bağlı öğe her koşumu birkaç saniye sürdürür; böylece örtüşme ölçülebilir.
SLOW = SOURCE.rstrip() + "\n  - action: click\n    target: {text: Yok}\n    optional: true\n"


def test_two_runs_overlap_and_each_runs_once(app, db, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    test = admin.post("/api/tests", json={"source": SLOW}).json()["id"]
    for _ in range(2):
        admin.post("/api/runs", json={"test_id": test, "environment_id": 1})
    stop = threading.Event()
    config = dataclasses.replace(load_config(), server_parallel=2, timeout_ms=3000)
    workers = start_workers(db, config, tmp_path / "art", stop)
    try:
        for _ in range(600):
            with db() as session:
                runs = list(session.scalars(select(Run)))
                if all(r.finished_at for r in runs):
                    break
            time.sleep(0.1)
    finally:
        stop.set()
        for worker in workers:
            worker.join()
    assert len(workers) == 2
    assert [(r.status, r.attempts) for r in runs] == [("passed", 1), ("passed", 1)]
    first, second = sorted(runs, key=lambda r: r.started_at)
    assert second.started_at < first.finished_at

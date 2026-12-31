"""Banka ölçeği: 16 koşum makinesi aynı anda iş alır; binlerce kayıtlık süzgeç sorgu sınırına takılmaz."""
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from sqlalchemy import select
from sqlalchemy.dialects import mssql

from app.adapters.persistence import repository
from app.adapters.persistence.db import Run, Test, among
from app.adapters.running import agents
from test_dashboard import server  # noqa: F401  (fixture: gerçek uvicorn sunucusu)
from test_platform import SOURCE, app, client, db  # noqa: F401

MACHINES, JOBS = 16, 160


def test_sixteen_machines_take_each_job_once(server, db):  # noqa: F811
    with db.begin() as session:
        tokens = [agents.create(session, "admin", f"vm{i}", agents.AGENT, "filo", None)[1]
                  for i in range(MACHINES)]
        test_id = repository.save_test(session, SOURCE, "admin").id
        while len(session.scalars(select(Run.id)).all()) < JOBS:
            for run in repository.enqueue(session, test_id, 1, "admin"):
                run.target = "filo"

    def machine(token):
        taken, failures, idle = [], [], 0
        headers = {"Authorization": f"Bearer {token}", "X-Requested-With": "tap"}
        with httpx.Client(base_url=server, timeout=60, headers=headers) as api:
            while idle < 3:  # aynı anda soran makine boş dönebilir; bir kez daha sorar
                reply = api.post("/api/agent/poll")
                if reply.status_code != 200:
                    failures.append(("poll", reply.status_code))
                    idle += 1
                    continue
                job = reply.json()["job"]
                if not job:
                    idle += 1
                    time.sleep(0.2)
                    continue
                idle = 0
                taken.append(job["id"])
                step = {"number": 1, "description": "x", "passed": True}
                for path, body in (("steps", step), ("finish", {"status": "passed"})):
                    reply = api.post(f"/api/agent/jobs/{job['id']}/{path}", json=body)
                    if reply.status_code != 200:
                        failures.append((path, reply.status_code))
        return taken, failures

    started = time.perf_counter()
    with ThreadPoolExecutor(MACHINES) as pool:
        results = list(pool.map(machine, tokens))
    print(f"{MACHINES} makine, {JOBS} koşum: {time.perf_counter() - started:.1f} sn")
    taken = [job for jobs, _ in results for job in jobs]
    assert not [f for _, failures in results for f in failures]
    with db.begin() as session:
        states = session.execute(select(Run.status, Run.attempts)).all()
    assert len(taken) == len(set(taken)) == len(states)
    assert set(states) == {("passed", 1)}


def test_large_id_lists_become_no_query_parameters():
    query = select(Test.id).where(among(Test.id, range(5000))).compile(
        dialect=mssql.dialect(), compile_kwargs={"render_postcompile": True})
    text = str(query)
    assert "4999" in text and "?" not in text  # değerler sorgunun içinde
    assert text.count(" IN ") == 6             # 900'lük dilimler


def test_more_tests_than_one_query_can_name(app, db):  # noqa: F811
    api = client(app, "admin")
    with db.begin() as session:
        ids = [repository.save_test(session, SOURCE.replace("name: ", f"name: T{i} #", 1), "admin").id
               for i in range(2150)]  # SQL Server 2100 parametre alır
    reply = api.post("/api/quick-runs", json={"name": "Hepsi", "test_ids": ids, "environment_id": 1})
    assert reply.status_code == 202, reply.text
    assert api.get("/api/suites").json()[0]["count"] == len(ids)
    too_many = list(range(1, 10_002))
    assert api.post("/api/suites", json={"name": "x", "test_ids": too_many}).status_code == 422
    with db.begin() as session:  # koşumlar sürmediği için silinebilir
        assert len(session.scalars(select(Run.id)).all()) >= len(ids)
    assert api.post("/api/tests/delete", json={"test_ids": ids}).json() == {"deleted": len(ids)}

"""Genel bakış: süzgeçler, önceki dönem, kararsız / kalan / yavaş testler, süre."""
from datetime import timedelta

from app.adapters.persistence import repository, stats
from app.adapters.persistence.db import Agent, now
from test_platform import SOURCE, client, db, app  # noqa: F401  (fixtures)


def add_run(session, test_id, status, age_days=0, took=None, environment=1):
    run, = repository.enqueue(session, test_id, environment, "t")
    run.status = status
    run.created_at = now() - timedelta(days=age_days)
    if status in ("passed", "failed", "error"):
        run.finished_at = now()
        if took is not None:
            run.started_at = run.finished_at - timedelta(seconds=took)
    return run.id


def test_dashboard_numbers_and_filters(db):  # noqa: F811
    with db.begin() as session:
        stable = repository.save_test(session, SOURCE, "t").id
        other = repository.save_test(
            session, SOURCE.replace("name: ", "name: Diğer ", 1) + "screen: Kredi\n", "t").id
        add_run(session, stable, "passed", took=2)
        add_run(session, stable, "failed", took=4)
        add_run(session, other, "passed", took=10)
        add_run(session, stable, "passed", age_days=20)  # önceki dönem
        add_run(session, stable, "queued")
        session.add(Agent(name="m1", kind="agent", token_hash="x", last_seen=now()))
        session.add(Agent(name="m2", kind="agent", token_hash="y"))
    with db.begin() as session:
        d = stats.dashboard(session, 14, None, None, machines=True)
        assert (d["tests"], d["runs"], d["failed"], d["pass_rate"]) == (2, 4, 1, 67)
        assert d["previous"] == {"runs": 1, "failed": 0, "pass_rate": 100}
        assert d["passed"] == 2 and d["causes"] == [{"cause": "Belirlenemedi", "count": 1}]
        assert d["avg_seconds"] == 5.3 and d["queued"] == 1 and len(d["trend"]) == 14
        assert [t["test_id"] for t in d["top_failing"]] == [stable]
        assert [(t["test_id"], t["passed"], t["failed"]) for t in d["flaky"]] == [(stable, 1, 1)]
        assert [t["test_id"] for t in d["slowest"]] == [other, stable]
        assert [(m["name"], m["online"]) for m in d["machines"]] == [("m1", True), ("m2", False)]
        only = stats.dashboard(session, 14, None, "Kredi", machines=False)
        assert (only["tests"], only["runs"], only["machines"]) == (1, 1, [])
        assert stats.dashboard(session, 14, 999, None, False)["runs"] == 0
        assert stats.dashboard(session, 30, None, None, False)["runs"] == 5
        assert stats.dashboard(session, 5, None, None, False)["days"] == 14  # geçersiz dönem


def test_changes_compare_each_result_with_the_previous_one(db):  # noqa: F811
    with db.begin() as session:
        ids = {name: repository.save_test(session, SOURCE.replace("name: ", f"name: {name} ", 1), "t").id
               for name in ("yeni", "hala", "duzelen", "saglam", "eski")}
        for name, history in (("yeni", ("passed", "failed")), ("hala", ("failed", "error")),
                              ("duzelen", ("failed", "passed")), ("saglam", ("passed", "passed"))):
            for age, status in zip((1, 0), history):
                add_run(session, ids[name], status, age_days=age)
        add_run(session, ids["eski"], "failed", age_days=10)  # dönem dışında
        add_run(session, ids["yeni"], "queued")               # sonucu olmayan koşum sayılmaz
    with db.begin() as session:
        found = stats.dashboard(session, 7, None, None, False)["changes"]
        assert [(c["test_id"], c["kind"]) for c in found] == [
            (ids["yeni"], "new"), (ids["hala"], "still"), (ids["duzelen"], "fixed")]


def test_coverage_shows_screens_that_need_attention(db):  # noqa: F811
    with db.begin() as session:
        make = lambda name, screen: repository.save_test(
            session, SOURCE.replace("name: ", f"name: {name} ", 1) + f"screen: {screen}\n", "t").id
        add_run(session, make("a", "Kredi"), "passed")
        add_run(session, make("b", "Kart"), "failed", age_days=40)  # dönem dışı da sayılır
        make("c", "Kart")
    with db.begin() as session:
        assert stats.dashboard(session, 7, None, None, False)["coverage"] == [
            {"screen": "Kart", "tests": 2, "never": 1, "days_ago": 40},
            {"screen": "Kredi", "tests": 1, "never": 0, "days_ago": 0}]


def test_requirement_coverage_uses_latest_result(db):  # noqa: F811
    with db.begin() as session:
        make = lambda name, wanted: repository.save_test(
            session, SOURCE.replace("name: ", f"name: {name} ", 1) + f"requirements: [{wanted}]\n", "t").id
        first, _ = make("a", "krd-1, KRD-2"), make("b", "KRD-1")
        add_run(session, first, "failed", age_days=2)
        add_run(session, first, "passed")
    with db.begin() as session:
        assert stats.dashboard(session, 7, None, None, False)["requirements"] == [
            {"requirement": "KRD-1", "tests": 2, "passed": 1, "failed": 0, "never": 1},
            {"requirement": "KRD-2", "tests": 1, "passed": 1, "failed": 0, "never": 0}]


def test_duration_ignores_queue_time(db):  # noqa: F811
    with db.begin() as session:
        test_id = repository.save_test(session, SOURCE, "t").id
        repository.enqueue(session, test_id, 1, "t")[0].created_at = now() - timedelta(hours=1)
    with db.begin() as session:
        run = repository.claim_next(session)
        run.finished_at = now()
        assert stats.seconds(run) < 5


def test_dashboard_endpoint_accepts_filters(app):  # noqa: F811
    admin = client(app, "admin")
    reply = admin.get("/api/dashboard?days=90&environment=1&screen=Yok")
    assert reply.status_code == 200 and reply.json()["days"] == 90 and reply.json()["recent"] == []
    assert client(app).get("/api/dashboard").status_code == 401

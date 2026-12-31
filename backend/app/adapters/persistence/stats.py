"""Genel bakış sayıları. Ekip kapsamı sorgulara db.py'deki dinleyiciyle uygulanır."""
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.orm import Session

from app.adapters.persistence.db import Agent, Environment, Product, Run, RunStep, Test, TestVersion, now
from app.domain.failure import likely_cause
from app.domain.values import row_name

PERIODS = (7, 14, 30, 90)
TOP = 5
ONLINE = timedelta(seconds=60)  # ajan bu süre içinde ses vermediyse çevrimdışı
ALARM_SAMPLE = 20  # daha az koşumda oran anlamsız


def seconds(run) -> float | None:
    """Koşum süresi; kuyrukta bekleme sayılmaz (eski kayıtlarda başlama anı yoktur)."""
    if not run.finished_at or not run.started_at:
        return None
    return (run.finished_at - run.started_at).total_seconds()


def _bad(row) -> bool:
    return row.status in ("failed", "error")


def _totals(rows: list) -> dict:
    passed = sum(row.status == "passed" for row in rows)
    failed = sum(_bad(row) for row in rows)
    return {"runs": len(rows), "failed": failed,
            "pass_rate": round(100 * passed / (passed + failed)) if passed + failed else None}


def changes(everything: list, start: datetime) -> list[dict]:
    """Her testin (ortam ve veri satırı ayrı) son sonucu bir öncekiyle karşılaştırılır.

    new: yeni kaldı · still: hâlâ kalıyor · fixed: düzeldi. Son koşumu dönem dışındaysa sayılmaz.
    """
    history: dict[tuple, list] = {}
    for row in everything:
        if row.status == "passed" or _bad(row):
            history.setdefault((row.test_id, row.environment_id, row.data_row), []).append(row)
    found = []
    for items in history.values():
        last = items[-1]
        before = items[-2] if len(items) > 1 else None
        if last.created_at < start:
            continue
        if _bad(last):
            kind = "still" if before and _bad(before) else "new"
        elif before and _bad(before):
            kind = "fixed"
        else:
            continue
        found.append({"kind": kind, "test": last.name, "test_id": last.test_id, "last_run": last.id,
                      "environment_id": last.environment_id, "row": row_name(last.data_row, last.data_label)})
    order = ("new", "still", "fixed")
    return sorted(found, key=lambda c: (order.index(c["kind"]), c["test"]))


def screen_label(project: str | None, screen: str | None) -> str:
    """Aynı adlı ekranlar projeye göre ayrılır: "Proje / Ekran"."""
    if not screen:
        return "(ekransız)"
    return f"{project} / {screen}" if project else screen


def screen_pairs(db: Session) -> list:
    """(proje id, proje adı, ekran): testlerde geçen her ekran."""
    query = select(Test.product_id, Product.name, Test.screen).outerjoin(Product, Test.product_id == Product.id)
    return db.execute(query.distinct()).all()


def on_screen(db: Session, label: str):
    """Ekran süzgeci koşulu."""
    found = [and_(Test.product_id == product_id, Test.screen == screen)
             for product_id, project, screen in screen_pairs(db) if screen_label(project, screen) == label]
    return or_(false(), *found)


def coverage(db: Session, environment: int | None, screen: str | None, moment: datetime) -> list[dict]:
    """Ekran başına test sayısı, hiç koşmamış testler ve son koşum (dönem süzgecinden bağımsız)."""
    last = (select(TestVersion.test_id, func.max(Run.created_at).label("at"))
            .select_from(Run).join(TestVersion, Run.version_id == TestVersion.id)
            .where(Run.status != "cancelled").group_by(TestVersion.test_id))
    if environment:
        last = last.where(Run.environment_id == environment)
    ran = dict(db.execute(last).all())
    query = select(Test.id, Test.screen, Product.name).outerjoin(Product, Test.product_id == Product.id)
    if screen is not None:
        query = query.where(on_screen(db, screen))
    found: dict[str, list] = {}
    for test_id, name, project in db.execute(query):
        found.setdefault(screen_label(project, name), []).append(ran.get(test_id))
    result = [{"screen": name, "tests": len(times), "never": sum(t is None for t in times),
               "days_ago": (moment - max(filter(None, times))).days if any(times) else None}
              for name, times in found.items()]
    # en ihtiyaçlı üstte: hiç koşmayan testi olan, sonra en uzun süredir koşmayan
    return sorted(result, key=lambda c: (-c["never"], -(c["days_ago"] if c["days_ago"] is not None else 10**6), c["screen"]))


def requirements(db: Session, environment: int | None) -> list[dict]:
    """Gereksinim başına bağlı testlerin SON sonuçları (dönem süzgecinden bağımsız)."""
    query = (select(TestVersion.test_id, Run.status).select_from(Run)
             .join(TestVersion, Run.version_id == TestVersion.id)
             .where(Run.status.in_(("passed", "failed", "error"))).order_by(Run.created_at))
    if environment:
        query = query.where(Run.environment_id == environment)
    last = dict(db.execute(query).all())  # sonraki koşum öncekinin yerine geçer
    found: dict[str, list] = {}
    for test_id, wanted in db.execute(select(Test.id, Test.requirements)):
        for name in wanted or []:
            found.setdefault(name, []).append(last.get(test_id))
    return [{"requirement": name, "tests": len(results), "passed": results.count("passed"),
             "failed": sum(r in ("failed", "error") for r in results), "never": results.count(None)}
            for name, results in sorted(found.items())]


def healing_alarm(db: Session, rows: list, start: datetime, limit: int) -> dict | None:
    """Yedek seçiciyle geçen koşum oranı eşiği aşarsa uyarı: senaryolar eskiyor demektir."""
    if not limit or len(rows) < ALARM_SAMPLE:
        return None
    ids = {row.id for row in rows}
    healed = ids & set(db.scalars(select(RunStep.run_id).join(Run, RunStep.run_id == Run.id)
                                  .where(Run.created_at >= start, RunStep.healed.is_not(None))))
    percent = round(100 * len(healed) / len(ids), 1)
    return {"percent": percent, "limit": limit, "runs": len(healed)} if percent > limit else None


def dashboard(db: Session, days: int, environment: int | None, screen: str | None,
              machines: bool, healing_limit: int = 0) -> dict:
    days = days if days in PERIODS else 14
    moment = now()
    start = datetime.combine(moment.date() - timedelta(days=days - 1), datetime.min.time())
    query = (select(Run.id, Run.status, Run.created_at, Run.started_at, Run.finished_at,
                    Run.data_row, Run.data_label, Run.tries, Run.error, Run.environment_id, Run.version_id, Test.id.label("test_id"),
                    Test.name, Test.screen, Run.cause,
                    Product.name.label("project"))
             .select_from(Run).join(TestVersion, Run.version_id == TestVersion.id)
             .join(Test, TestVersion.test_id == Test.id)
             .outerjoin(Product, Test.product_id == Product.id)
             .where(Run.created_at >= start - timedelta(days=days),  # önceki dönem dahil
                    Run.status != "cancelled")  # iptal edilen koşum sonuç sayılmaz
             .order_by(Run.created_at))
    if environment:
        query = query.where(Run.environment_id == environment)
    if screen is not None:
        query = query.where(on_screen(db, screen))
    everything = db.execute(query).all()
    rows = [row for row in everything if row.created_at >= start]

    per_day = Counter((row.created_at.date(), "failed" if _bad(row) else row.status) for row in rows)
    screens: dict[str, Counter] = {}
    tests: dict[int, list] = {}
    repeats: dict[tuple, list] = {}  # aynı sürüm + veri satırı + ortam
    for row in rows:
        screens.setdefault(screen_label(row.project, row.screen), Counter())["failed" if _bad(row) else row.status] += 1
        tests.setdefault(row.test_id, []).append(row)
        repeats.setdefault((row.version_id, row.data_row, row.environment_id), []).append(row)

    failing, slowest = [], []
    for test_id, items in tests.items():
        bad = [row for row in items if _bad(row)]
        if bad:
            failing.append({"test_id": test_id, "test": bad[-1].name, "failed": len(bad),
                            "runs": len(items), "last_run": bad[-1].id})
        timed = [(seconds(row), row) for row in items if seconds(row) is not None]
        if timed:
            slowest.append({"test_id": test_id, "test": timed[-1][1].name,
                            "seconds": round(sum(s for s, _ in timed) / len(timed), 1),
                            "last_run": timed[-1][1].id})
    flaky: dict[int, dict] = {}
    for items in repeats.values():
        done = [row for row in items if row.status == "passed" or _bad(row)]
        passed = sum(row.status == "passed" for row in done)
        retried = any(row.status == "passed" and row.tries > 1 for row in done)
        if 0 < passed < len(done) or retried:
            flaky[done[-1].test_id] = {"test_id": done[-1].test_id, "test": done[-1].name,
                                       "passed": passed, "failed": len(done) - passed,
                                       "last_run": done[-1].id}

    errors: dict[str, list] = {}
    for run_id, error in db.execute(select(RunStep.run_id, RunStep.error).join(Run, RunStep.run_id == Run.id)
                                    .where(Run.created_at >= start, Run.status.in_(("failed", "error")),
                                           RunStep.passed == false())):
        errors.setdefault(run_id, []).append(error)
    reasons = {row.id: row.cause or likely_cause(row.status, [row.error, *errors.get(row.id, [])])
               for row in rows if _bad(row)}
    causes = Counter(reasons.values())

    durations = [s for s in map(seconds, rows) if s is not None]
    active = dict(db.execute(select(Run.status, func.count(Run.id))
                             .where(Run.status.in_(("queued", "running", "cancelling")))
                             .group_by(Run.status)).all())
    count = select(func.count(Test.id))
    if screen is not None:
        count = count.where(on_screen(db, screen))
    result = {
        "days": days, "tests": db.scalar(count), **_totals(rows),
        "previous": _totals([row for row in everything if row.created_at < start]),
        "passed": sum(row.status == "passed" for row in rows),
        "changes": [{**c, "cause": reasons.get(c["last_run"], "")} for c in changes(everything, start)],
        "coverage": coverage(db, environment, screen, moment),
        "requirements": requirements(db, environment),
        "healing_alarm": healing_alarm(db, rows, start, healing_limit),
        "causes": [{"cause": name, "count": n} for name, n in causes.most_common()],
        "avg_seconds": round(sum(durations) / len(durations), 1) if durations else None,
        "queued": active.get("queued", 0), "running": active.get("running", 0) + active.get("cancelling", 0),
        "trend": [{"day": str(day), "passed": per_day[day, "passed"], "failed": per_day[day, "failed"]}
                  for day in (start.date() + timedelta(days=i) for i in range(days))],
        "screens": sorted(({"screen": name, "passed": c["passed"], "failed": c["failed"]}
                           for name, c in screens.items()), key=lambda s: (-s["failed"], s["screen"])),
        "top_failing": sorted(failing, key=lambda t: (-t["failed"], t["test"]))[:TOP],
        "flaky": sorted(flaky.values(), key=lambda t: (-t["failed"], t["test"]))[:TOP],
        "slowest": sorted(slowest, key=lambda t: -t["seconds"])[:TOP],
        "environments": [{"id": e.id, "name": e.name}
                         for e in db.scalars(select(Environment).order_by(Environment.name))],
        "screen_names": sorted({screen_label(project, name) for _, project, name in screen_pairs(db) if name}),
        "recent_ids": [row.id for row in reversed(rows[-30:])],
        "machines": [],
    }
    if machines:
        agents = db.scalars(select(Agent).where(Agent.kind == "agent", Agent.active)
                            .order_by(Agent.name))
        result["machines"] = [{"name": a.name, "group": a.group or "",
                               "platforms": (a.platforms or "web").replace(",", ", "),
                               "online": bool(a.last_seen and moment - a.last_seen < ONLINE)}
                              for a in agents]
    return result

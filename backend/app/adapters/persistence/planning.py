"""Set ve plan yönetimi, toplu koşum. Koşum hiyerarşisi: test → set → plan."""
import uuid
from datetime import datetime

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.adapters.access import audit
from app.adapters.persistence import repository
from app.adapters.running import agents
from app.adapters.persistence.library import _named
from app.adapters.persistence.db import Batch, Environment, Plan, Product, Run, Suite, Test, among
from app.adapters.ops.logs import log


def suite_tests(db: Session, suite: Suite, versions: bool = False) -> list[Test]:
    """Elle seçilenler + ekran/etiket kuralına uyanlar (yeni testler kendiliğinden girer)."""
    chosen, picked = [], set(suite.test_ids)
    query = select(Test).where(Test.project_id == suite.project_id).order_by(Test.screen, Test.name)
    if versions:  # koşum başlatırken sürümler tek seferde okunur; listeler için gerekmez
        query = query.options(selectinload(Test.versions))
    for test in db.scalars(query):
        by_rule = ((suite.screen or suite.tag)
                   and suite.screen in ("", test.screen)
                   and suite.product_id in (None, test.product_id)
                   and (not suite.tag or suite.tag in test.tags))
        if by_rule or test.id in picked:
            chosen.append(test)
    return chosen


def _existing(db: Session, model, ids: list[int], label: str) -> list:
    rows = {row.id: row for row in db.scalars(select(model).where(among(model.id, ids)))}
    found = [rows.get(item) for item in ids]
    if not all(found):
        raise LookupError(f"{label} bulunamadı")
    return found


def _same_team(owner, items: list) -> None:
    if any(item.project_id != owner.project_id for item in items):
        raise ValueError("farklı ekiplerin kayıtları birlikte kullanılamaz")


def save_suite(db: Session, actor: str, suite_id: int | None, name: str, screen: str,
               tag: str, test_ids: list[int], product_id: int | None = None) -> Suite:
    tests = _existing(db, Test, test_ids, "test")
    suite = _named(db, Suite, suite_id, name)
    product = _existing(db, Product, [product_id], "proje") if product_id and screen.strip() else []
    _same_team(suite, tests + product)
    suite.screen, suite.tag, suite.test_ids = screen.strip(), tag.strip(), test_ids
    suite.product_id = product[0].id if product else None
    db.add(suite)
    db.flush()
    audit.record(db, actor, "suite.saved", suite_id=suite.id, screen=suite.screen,
                 project_id=suite.product_id, tag=suite.tag, test_ids=test_ids)
    return suite


def save_plan(db: Session, actor: str, plan_id: int | None, name: str, environment_id: int,
              suite_ids: list[int], run_time: str = "", run_days: list[int] | None = None, target: str = "", priorities: str = "",
              browser: str = "") -> Plan:
    if run_time and not run_days:
        raise ValueError("zamanlama için en az bir gün seçin")
    suites = _existing(db, Suite, suite_ids, "set")
    _existing(db, Environment, [environment_id], "ortam")
    plan = _named(db, Plan, plan_id, name)
    _same_team(plan, suites)
    agents.check_target(db, target)
    plan.environment_id, plan.suite_ids, plan.target = environment_id, suite_ids, target
    plan.priorities, plan.browser = priorities, browser
    plan.run_time, plan.run_days = run_time or None, sorted(set(run_days or []))
    # Bugünün saati geçmişse kaydeder kaydetmez koşmasın; yarından başlar.
    moment = datetime.now()
    plan.last_scheduled = (moment.date().isoformat()
                           if run_time and moment.strftime("%H:%M") >= run_time else None)
    db.add(plan)
    db.flush()
    audit.record(db, actor, "plan.saved", plan_id=plan.id, suite_ids=suite_ids,
                 environment_id=environment_id, run_time=run_time, run_days=plan.run_days)
    return plan


def delete_plan(db: Session, actor: str, plan_id: int) -> Plan:
    """Geçmiş koşumlar kalır; yalnız plan tanımı silinir."""
    plan = _existing(db, Plan, [plan_id], "plan")[0]
    audit.record(db, actor, "plan.deleted", plan_id=plan.id, name=plan.name)
    db.delete(plan)
    return plan


def delete_suite(db: Session, actor: str, suite_id: int) -> Suite:
    suite = _existing(db, Suite, [suite_id], "set")[0]
    users = [plan.name for plan in db.scalars(select(Plan)) if suite.id in plan.suite_ids]
    if users:
        raise ValueError(f"set şu planlarda kullanılıyor: {', '.join(sorted(users))}")
    audit.record(db, actor, "suite.deleted", suite_id=suite.id, name=suite.name)
    db.delete(suite)
    return suite


def _new_batch(db: Session, actor: str, title: str, environment_id: int, team: int) -> Batch:
    batch = Batch(id=uuid.uuid4().hex, title=title, environment_id=environment_id, project_id=team,
                  requested_by=actor)
    db.add(batch)
    db.flush()
    return batch


def start_test(db: Session, actor: str, test_id: int, environment_id: int,
               target: str = "", visible: bool = False,
               browser: str = "") -> tuple[list[Run], Batch | None]:
    """Tek test; birden çok veri satırı varsa sonuçlar bir grupta toplanır."""
    agents.check_target(db, target)
    runs = repository.enqueue(db, test_id, environment_id, actor, browser)
    for run in runs:
        run.target, run.visible = target, visible
    if len(runs) == 1:
        return runs, None
    batch = _new_batch(db, actor, f"Veri: {db.get(Test, test_id).name}", environment_id,
                       runs[0].project_id)
    for run in runs:
        run.batch_id = batch.id
    return runs, batch


def start_batch(db: Session, actor: str, title: str, environment_id: int,
                suites: list[Suite], target: str = "", priorities: str = "",
                plan_id: int | None = None, browser: str = "") -> Batch:
    """Setlerdeki testleri (yinelenen bir kez) kuyruğa alır."""
    wanted = priorities.split(",") if priorities else []
    tests = {test.id: test for suite in suites for test in suite_tests(db, suite, versions=True)
             if not wanted or test.priority in wanted}
    if wanted:
        title = f"{title} (yalnız {', '.join(wanted)})"
    if not tests:
        raise ValueError("çalıştırılacak test yok")
    _existing(db, Environment, [environment_id], "ortam")
    # Onaysız testler grubu durdurmaz; atlanır ve başlıkta söylenir.
    ready = [key for key, test in tests.items() if repository.runnable(db, test)]
    if not ready:
        raise ValueError("onaylı test yok")
    skipped = [test.name for key, test in tests.items() if key not in ready]
    if skipped:
        title = f"{title} ({len(skipped)} onaysız test atlandı)"
    batch = _new_batch(db, actor, title, environment_id, suites[0].project_id)
    batch.skipped, batch.plan_id = skipped, plan_id
    agents.check_target(db, target)
    for test_id in ready:
        for run in repository.enqueue(db, test_id, environment_id, actor, browser):
            run.batch_id, run.target = batch.id, target
    audit.record(db, actor, "batch.queued", batch_id=batch.id, title=title, tests=len(ready))
    return batch


def run_suite(db: Session, actor: str, suite_id: int, environment_id: int,
              target: str = "", browser: str = "") -> Batch:
    suite = _existing(db, Suite, [suite_id], "set")[0]
    return start_batch(db, actor, f"Set: {suite.name}", environment_id, [suite], target,
                       browser=browser)


def run_plan(db: Session, actor: str, plan_id: int, browser: str = "") -> Batch:
    plan = _existing(db, Plan, [plan_id], "plan")[0]
    suites = _existing(db, Suite, plan.suite_ids, "set")
    return start_batch(db, actor, f"Plan: {plan.name}", plan.environment_id, suites,
                       plan.target or "", plan.priorities or "", plan.id,
                       browser or plan.browser or "")


def quick_run(db: Session, actor: str, name: str, test_ids: list[int], environment_id: int,
              plan_id: int | None = None, target: str = "", browser: str = "") -> Batch:
    """Testlerden set → plan → koşum. Var olan planın ayarları korunur, yalnız set eklenir."""
    suite = save_suite(db, actor, None, name, "", "", test_ids)
    if plan_id is None:
        plan = save_plan(db, actor, None, name, environment_id, [suite.id], target=target)
    else:
        plan = _existing(db, Plan, [plan_id], "plan")[0]
        _same_team(plan, [suite])
        plan.suite_ids = [*plan.suite_ids, suite.id]
        audit.record(db, actor, "plan.saved", plan_id=plan.id, suite_ids=plan.suite_ids,
                     environment_id=plan.environment_id, run_time=plan.run_time, run_days=plan.run_days)
    return run_plan(db, actor, plan.id, browser)


def run_due(db: sessionmaker, moment: datetime) -> int:
    """Zamanı gelen planları günde bir kez başlatır; başlatılan sayısını döner."""
    today, clock, started = moment.date().isoformat(), moment.strftime("%H:%M"), 0
    with db.begin() as session:
        due = [p.id for p in session.scalars(select(Plan).where(Plan.run_time.is_not(None)))
               if p.last_scheduled != today and moment.weekday() in p.run_days
               and clock >= p.run_time]
    for plan_id in due:
        try:
            with db.begin() as session:
                # Koşullu güncelleme: iki worker aynı planı başlatamaz.
                claimed = session.execute(update(Plan).where(
                    Plan.id == plan_id,
                    or_(Plan.last_scheduled.is_(None), Plan.last_scheduled != today),
                ).values(last_scheduled=today))
                if claimed.rowcount == 1:
                    run_plan(session, "zamanlayıcı", plan_id)
                    started += 1
        except (ValueError, LookupError):
            log.exception("schedule_error", extra={"data": {"plan_id": plan_id}})
    return started

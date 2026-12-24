"""Set ve plan yönetimi, toplu koşum. Koşum hiyerarşisi: test → set → plan."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters import audit, repository
from app.adapters.db import Batch, Environment, Plan, Suite, Test


def suite_tests(db: Session, suite: Suite) -> list[Test]:
    """Elle seçilenler + ekran/etiket kuralına uyanlar (yeni testler kendiliğinden girer)."""
    chosen = []
    for test in db.scalars(select(Test).order_by(Test.screen, Test.name)):
        by_rule = ((suite.screen or suite.tag)
                   and suite.screen in ("", test.screen)
                   and (not suite.tag or suite.tag in test.tags))
        if by_rule or test.id in suite.test_ids:
            chosen.append(test)
    return chosen


def _existing(db: Session, model, ids: list[int], label: str) -> list:
    found = [db.get(model, item) for item in ids]
    if not all(found):
        raise LookupError(f"{label} bulunamadı")
    return found


def _upsert(db: Session, model, item_id: int | None, name: str):
    item = model() if item_id is None else db.get(model, item_id)
    if not item:
        raise LookupError("kayıt bulunamadı")
    other = db.scalar(select(model).where(model.name == name))
    if other and other.id != item_id:
        raise ValueError("bu ad zaten kullanılıyor")
    item.name = name
    return item


def save_suite(db: Session, actor: str, suite_id: int | None, name: str, screen: str,
               tag: str, test_ids: list[int]) -> Suite:
    _existing(db, Test, test_ids, "test")
    suite = _upsert(db, Suite, suite_id, name)
    suite.screen, suite.tag, suite.test_ids = screen.strip(), tag.strip(), test_ids
    db.add(suite)
    db.flush()
    audit.record(db, actor, "suite.saved", suite_id=suite.id, screen=suite.screen,
                 tag=suite.tag, test_ids=test_ids)
    return suite


def save_plan(db: Session, actor: str, plan_id: int | None, name: str, environment_id: int,
              suite_ids: list[int]) -> Plan:
    _existing(db, Suite, suite_ids, "set")
    _existing(db, Environment, [environment_id], "ortam")
    plan = _upsert(db, Plan, plan_id, name)
    plan.environment_id, plan.suite_ids = environment_id, suite_ids
    db.add(plan)
    db.flush()
    audit.record(db, actor, "plan.saved", plan_id=plan.id, suite_ids=suite_ids,
                 environment_id=environment_id)
    return plan


def start_batch(db: Session, actor: str, title: str, environment_id: int,
                suites: list[Suite]) -> Batch:
    """Setlerdeki testleri (yinelenen bir kez) kuyruğa alır."""
    tests = {test.id: test for suite in suites for test in suite_tests(db, suite)}
    if not tests:
        raise ValueError("çalıştırılacak test yok")
    _existing(db, Environment, [environment_id], "ortam")
    batch = Batch(id=uuid.uuid4().hex, title=title, environment_id=environment_id,
                  requested_by=actor)
    db.add(batch)
    db.flush()
    for test_id in tests:
        repository.enqueue(db, test_id, environment_id, actor).batch_id = batch.id
    audit.record(db, actor, "batch.queued", batch_id=batch.id, title=title, tests=len(tests))
    return batch


def run_suite(db: Session, actor: str, suite_id: int, environment_id: int) -> Batch:
    suite = _existing(db, Suite, [suite_id], "set")[0]
    return start_batch(db, actor, f"Set: {suite.name}", environment_id, [suite])


def run_plan(db: Session, actor: str, plan_id: int) -> Batch:
    plan = _existing(db, Plan, [plan_id], "plan")[0]
    suites = _existing(db, Suite, plan.suite_ids, "set")
    return start_batch(db, actor, f"Plan: {plan.name}", plan.environment_id, suites)

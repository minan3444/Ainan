"""Test kaydetme ve koşum kuyruğu."""
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.adapters import audit, library
from app.adapters.db import Environment, Project, Run, Test, TestVersion, now
from app.adapters.files import expand, load_yaml, parse_test
from app.domain.values import VARIABLE

LEASE, MAX_ATTEMPTS = timedelta(minutes=10), 2


def seed(db: Session, demo_url: str) -> None:
    if not db.scalar(select(Project).limit(1)):
        db.add(Project(name="Varsayılan"))
    if not db.scalar(select(Environment).limit(1)):
        db.add(Environment(name="demo", variables={"base_url": demo_url}))


def save_test(db: Session, source: str, actor: str, test_id: int | None = None) -> Test:
    """Yapıyı doğrular ve yeni sürüm ekler. Değişkenler koşum anında çözülür."""
    blocks = library.block_steps(db)
    used = str(expand(load_yaml(source), blocks))
    placeholders = {name: "x" for name in VARIABLE.findall(used)}
    case = parse_test(source, placeholders, blocks=blocks)
    if test_id is None:
        test = Test(project_id=db.scalar(select(Project.id).limit(1)), name=case.name)
        db.add(test)
    else:
        test = db.get(Test, test_id)
        if not test:
            raise LookupError("test bulunamadı")
        test.name = case.name
    test.screen = case.screen.strip()
    test.tags = sorted({tag.strip() for tag in case.tags if tag.strip()})
    number = test.versions[-1].number + 1 if test.versions else 1
    test.versions.append(TestVersion(number=number, source=source, created_by=actor))
    db.flush()
    audit.record(db, actor, "test.saved", test_id=test.id, version=number)
    return test


def enqueue(db: Session, test_id: int, environment_id: int, actor: str) -> list[Run]:
    """Veri satırı olan testte her satır için bir koşum kuyruğa girer."""
    test = db.get(Test, test_id)
    if not test or not db.get(Environment, environment_id):
        raise LookupError("test veya ortam bulunamadı")
    version = test.versions[-1]
    rows = len(load_yaml(version.source).get("data") or [])
    runs = [Run(id=uuid.uuid4().hex, version_id=version.id, environment_id=environment_id,
                requested_by=actor, data_row=row) for row in (range(rows) if rows else [None])]
    db.add_all(runs)
    for run in runs:
        audit.record(db, actor, "run.queued", run_id=run.id, test_id=test_id)
    return runs


def claim_next(db: Session) -> Run | None:
    """Yarım kalan işleri geri alır, sıradakini işaretler."""
    stale = select(Run).where(Run.status == "running", Run.lease_until < now())
    for run in db.scalars(stale):
        if run.attempts < MAX_ATTEMPTS:
            run.status = "queued"
            run.steps.clear()
        else:
            run.status, run.finished_at = "error", now()
            run.error = "koşum iki kez yarım kaldı"
    db.flush()
    # Koşullu güncelleme: aynı işi iki worker alamaz (her veritabanında çalışır).
    queued = select(Run.id).where(Run.status == "queued").order_by(Run.created_at).limit(5)
    for run_id in db.scalars(queued).all():
        taken = db.execute(update(Run).where(Run.id == run_id, Run.status == "queued").values(
            status="running", attempts=Run.attempts + 1, lease_until=now() + LEASE))
        if taken.rowcount == 1:
            return db.get(Run, run_id, populate_existing=True)
    return None

"""Saklama süresi (eski ekran görüntüleri silinir), koşum ve test silme. Denetim kaydı hep kalır."""
import shutil
from datetime import timedelta
from pathlib import Path

from sqlalchemy import delete as sql_delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.access import audit
from app.adapters.persistence.db import (Batch, HealingProposal, Locator, Run, RunStep, Suite, Test,
                                         TestVersion, among, now)


def clean(db: sessionmaker, artifacts: Path, days: int) -> int:
    """days gün öncesinden eski koşumların görüntülerini siler; silinen koşum sayısını döner."""
    if days <= 0:
        return 0
    with db.begin() as session:
        old = session.scalars(select(Run.id).join(RunStep).where(
            Run.finished_at < now() - timedelta(days=days),
            RunStep.screenshot.is_not(None)).distinct()).all()
        for run_id in old:
            # Yalnız veritabanında kayıtlı koşum kimliğinin klasörü silinir.
            shutil.rmtree(artifacts / run_id, ignore_errors=True)
            for step in session.get(Run, run_id).steps:
                step.screenshot = None
        if old:
            audit.record(session, "sistem", "artifacts.cleaned", runs=len(old), older_than_days=days)
    return len(old)


def delete_runs(session: Session, actor: str, runs: list[Run]) -> None:
    """Koşumları adımları ve önerileriyle siler; boş kalan toplu koşum da gider."""
    if any(run.status in ("running", "cancelling") for run in runs):
        raise ValueError("süren koşum silinemez; bitmesini bekleyin")
    ids, batches = [run.id for run in runs], {run.batch_id for run in runs if run.batch_id}
    test_of = dict(session.execute(select(TestVersion.id, TestVersion.test_id).where(
        among(TestVersion.id, {run.version_id for run in runs}))).all())
    audit.record_many(session, actor, "run.deleted", [
        {"run_id": run.id, "status": run.status, "test_id": test_of[run.version_id],
         "requested_by": run.requested_by} for run in runs])
    for column in (HealingProposal.run_id, RunStep.run_id, Run.id):  # tek tek değil, toplu
        session.execute(sql_delete(column.class_).where(among(column, ids)),
                        execution_options={"synchronize_session": False})
    for run in runs:
        session.expunge(run)
    kept = set(session.scalars(select(Run.batch_id).where(among(Run.batch_id, batches)).distinct()))
    session.execute(sql_delete(Batch).where(among(Batch.id, batches - kept)),
                    execution_options={"synchronize_session": False})


def delete_tests(session: Session, actor: str, tests: list[Test], stopped: bool = False) -> list[str]:
    """Testleri sürümleri ve koşumlarıyla siler, setlerden çıkarır; görüntüsü silinecek koşumları döner.
    stopped: sunucu kapalı, yarıda kalmış "sürüyor" koşumlar da silinir; değilse süren koşum reddedilir."""
    ids = {test.id for test in tests}
    runs = list(session.scalars(select(Run).join(TestVersion).where(among(TestVersion.test_id, ids))))
    for run in runs:
        if stopped and run.status in ("running", "cancelling"):
            run.status = "cancelled"
    delete_runs(session, actor, runs)
    for suite in session.scalars(select(Suite)):
        if ids & set(suite.test_ids):
            suite.test_ids = [i for i in suite.test_ids if i not in ids]
    for table in (HealingProposal, Locator, TestVersion):
        session.execute(sql_delete(table).where(among(table.test_id, ids)))
    audit.record_many(session, actor, "test.deleted", [{"test_id": t.id, "name": t.name} for t in tests])
    session.execute(sql_delete(Test).where(among(Test.id, ids)),
                    execution_options={"synchronize_session": False})
    return [run.id for run in runs]


def remove_artifacts(artifacts: Path, run_ids: list[str]) -> None:
    for run_id in run_ids:
        shutil.rmtree(artifacts / run_id, ignore_errors=True)

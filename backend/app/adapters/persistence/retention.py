"""Saklama süresi (eski ekran görüntüleri silinir) ve yöneticinin koşum silmesi. Denetim kaydı hep kalır."""
import shutil
from datetime import timedelta
from pathlib import Path

from sqlalchemy import delete as sql_delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.access import audit
from app.adapters.persistence.db import Batch, HealingProposal, Run, RunStep, now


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
    batches = {run.batch_id for run in runs if run.batch_id}
    for run in runs:
        audit.record(session, actor, "run.deleted", run_id=run.id, status=run.status,
                     test_id=run.version.test_id, requested_by=run.requested_by)
        session.execute(sql_delete(HealingProposal).where(HealingProposal.run_id == run.id))
        session.delete(run)
    session.flush()
    for batch_id in batches:
        if not session.scalar(select(Run.id).where(Run.batch_id == batch_id).limit(1)):
            session.delete(session.get(Batch, batch_id))


def remove_artifacts(artifacts: Path, run_ids: list[str]) -> None:
    for run_id in run_ids:
        shutil.rmtree(artifacts / run_id, ignore_errors=True)

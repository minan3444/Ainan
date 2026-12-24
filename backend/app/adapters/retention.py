"""Saklama süresi: eski ekran görüntüleri silinir. Koşum ve denetim kayıtları kalır."""
import shutil
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters import audit
from app.adapters.db import Run, RunStep, now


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

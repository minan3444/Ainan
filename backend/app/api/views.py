"""Birden çok uç noktanın kullandığı yanıt biçimleri."""
from typing import Literal

from app.adapters.persistence import stats
from app.adapters.persistence.db import Run, Test
from app.application.run_test import PRECONDITION
from app.domain.model import test_code


def approval(db_session, test: Test) -> str | None:
    if not db_session.info.get("four_eyes"):
        return None
    return "approved" if test.versions[-1].approved_by else "pending"


def needs_review(run: Run) -> bool:
    """Yedek seçiciyle geçen koşum, biri bakana kadar temiz geçti sayılmaz."""
    return run.status == "passed" and not run.reviewed_by and any(s.healed for s in run.steps)


Browser = Literal["", "chrome", "msedge"]  # "": ortamın, o da boşsa makinenin ayarı


def run_summary(run: Run) -> dict:
    return {"id": run.id, "status": run.status, "test_id": run.version.test_id,
            "test": run.version.test.name, "code": test_code(run.version.test_id),
            "priority": run.version.test.priority or "P2",
            "precondition": (run.error or "").startswith(PRECONDITION), "version": run.version.number,
            "environment": run.environment.name, "requested_by": run.requested_by,
            "row": None if run.data_row is None else run.data_row + 1,
            "healed": any(s.healed for s in run.steps), "review": needs_review(run), "reviewed_by": run.reviewed_by,
            "tries": run.tries, "quarantined": run.quarantined, "platform": run.platform,
            "browser": run.browser or "",
            "created_at": run.created_at.isoformat() + "Z", "seconds": stats.seconds(run)}

"""Koşumlar: başlatma, sonuç, silme, kalma nedeni, ekran görüntüsü ve rapor."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters.access import audit
from app.adapters.connectors import notify
from app.adapters.ops import report
from app.adapters.ops.config import Config
from app.adapters.persistence import planning as batches, repository, retention
from app.adapters.persistence.db import Batch, Run, User
from app.adapters.running import agents
from app.adapters.running.runners import checks
from app.api.views import Browser, needs_review, run_summary
from app.domain.failure import CAUSES, likely_cause


class RunRequest(BaseModel):
    test_id: int
    environment_id: int
    target: str = Field(default="", max_length=100)
    show_browser: bool = False
    browser: Browser = ""


class Cause(BaseModel):
    cause: str = Field(default="", max_length=100)  # boş: kural önerisine dön


def router(db: sessionmaker, require, config: Config, artifacts: Path) -> APIRouter:
    api = APIRouter()

    @api.post("/api/runs", status_code=202)
    def create_run(body: RunRequest, user: User = require("runner")):
        try:
            with db.begin() as session:
                runs, batch = batches.start_test(session, user.username, body.test_id,
                                                 body.environment_id, body.target,
                                                 body.show_browser, body.browser)
                return {"id": runs[0].id, "batch_id": batch.id if batch else None}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @api.get("/api/runs/{job}")
    def run_detail(job: str, user: User = require("viewer")):
        with db.begin() as session:
            run = session.get(Run, job)
            if not run:
                raise LookupError("koşum bulunamadı")
            cause = likely_cause(run.status, [run.error, *(s.error for s in run.steps if not s.passed)],
                                 run.tries)
            return {**run_summary(run), "error": run.error, "cause": run.cause or cause,
                    "cause_by_user": bool(run.cause), "causes": list(CAUSES),
                    "browser_warning": agents.browser_warning(session, config, [run]), "steps": [
                {"number": s.number, "description": s.description, "passed": s.passed,
                 "error": s.error, "screenshot": bool(s.screenshot), "healed": s.healed,
                 "evidence": s.evidence, "can_suggest": bool(not s.passed and s.page and s.target)}
                for s in run.steps]}

    def cancel(user: User, query) -> dict:
        with db.begin() as session:
            runs = session.scalars(query).all()  # ekip süzgeci sorguda uygulanır
            count = repository.cancel(session, user.username, runs)
            groups = {run.batch_id for run in runs}
        if not count:
            raise HTTPException(422, "iptal edilecek koşum yok; bitmiş olabilir")
        for batch_id in groups:  # grupta süren kalmadıysa bildirim kaybolmasın
            notify.batch_finished(db, config, batch_id)
        return {"cancelled": count}

    @api.post("/api/runs/{job}/cancel")
    def cancel_run(job: str, user: User = require("runner")):
        return cancel(user, select(Run).where(Run.id == job))

    @api.post("/api/batches/{batch_id}/cancel")
    def cancel_batch(batch_id: str, user: User = require("runner")):
        return cancel(user, select(Run).where(Run.batch_id == batch_id,
                                              Run.status.in_(("queued", "running"))))

    # Silme geri alınamaz ve denetim kaydına yazılır. Koşum geçmişini yalnız yönetici siler
    # (test silmek Koşucu ve üstüne açıktır ve o testin geçmişini de götürür; bkz. cases.py).
    def delete_runs(user: User, find) -> dict:
        try:
            with db.begin() as session:
                runs = find(session)
                if not runs:
                    raise LookupError("koşum bulunamadı")
                ids = [run.id for run in runs]
                retention.delete_runs(session, user.username, runs)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        retention.remove_artifacts(artifacts, ids)  # kayıt silindikten sonra
        return {"deleted": len(ids)}

    @api.delete("/api/runs/{job}")
    def delete_run(job: str, user: User = require("admin")):
        return delete_runs(user, lambda session: session.scalars(select(Run).where(Run.id == job)).all())

    @api.delete("/api/batches/{batch_id}")
    def delete_batch(batch_id: str, user: User = require("admin")):
        def find(session):
            batch = session.scalar(select(Batch).where(Batch.id == batch_id))
            return session.scalars(select(Run).where(Run.batch_id == batch.id)).all() if batch else []
        return delete_runs(user, find)

    @api.post("/api/runs/{job}/review")
    def review(job: str, user: User = require("designer")):
        with db.begin() as session:
            run = session.get(Run, job)
            if not run:
                raise LookupError("koşum bulunamadı")
            if not needs_review(run):
                raise HTTPException(422, "bu koşumda onay bekleyen iyileştirme yok")
            run.reviewed_by = user.username
            audit.record(session, user.username, "run.healing_reviewed", run_id=job)
        return {"ok": True}

    @api.put("/api/runs/{job}/cause")
    def set_cause(job: str, body: Cause, user: User = require("designer")):
        if body.cause and body.cause not in CAUSES:
            raise HTTPException(422, "bilinmeyen neden")
        with db.begin() as session:
            run = session.get(Run, job)
            if not run:
                raise LookupError("koşum bulunamadı")
            if run.status not in ("failed", "error"):
                raise HTTPException(422, "yalnız kalan koşumun nedeni düzeltilebilir")
            run.cause = body.cause or None
            audit.record(session, user.username, "run.cause_set", run_id=job, cause=body.cause)
        return {"ok": True}

    @api.get("/api/runs/{job}/steps/{number}/screenshot")
    def screenshot(job: str, number: int, user: User = require("viewer")):
        with db.begin() as session:
            run = session.get(Run, job)
            saved = next((s.screenshot for s in run.steps if s.number == number), None) if run else None
        if not saved or not Path(saved).resolve().is_relative_to(artifacts.resolve()) \
                or not Path(saved).is_file():
            raise LookupError("görüntü bulunamadı")
        return FileResponse(saved, media_type="image/png")

    @api.post("/api/runs/{job}/steps/{number}/baseline")
    def approve_baseline(job: str, number: int, user: User = require("designer")):
        with db.begin() as session:
            run = session.get(Run, job)
            if not run:
                raise LookupError("koşum bulunamadı")
            checks.approve(artifacts, config.baseline_dir, run.id, number)
            audit.record(session, user.username, "baseline.approved", run_id=run.id, step=number)
        return {"ok": True}

    def report_file(user: User, **which):
        with db.begin() as session:
            content = report.evidence(session, user.username, artifacts, **which)
        return Response(content, media_type="text/html; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=ainan-rapor.html"})

    @api.get("/api/runs/{job}/report.html")
    def run_report(job: str, user: User = require("viewer")):
        return report_file(user, run_id=job)

    @api.get("/api/batches/{batch_id}/report.html")
    def batch_report(batch_id: str, user: User = require("viewer")):
        return report_file(user, batch_id=batch_id)

    return api

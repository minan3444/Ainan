"""Sağlık, gösterge paneli ve denetim kaydı."""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.adapters.access import audit, security
from app.adapters.ops.config import Config
from app.adapters.persistence import stats
from app.adapters.persistence.db import AuditEntry, Run, User
from app.api.views import run_summary


def router(db: sessionmaker, require, config: Config) -> APIRouter:
    api = APIRouter()

    @api.get("/health")
    def health():
        """İzleme araçları için (girişsiz): yalnız "ayakta mı"; sürüm veya ayrıntı vermez."""
        try:
            with db.begin() as session:
                session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse({"status": "down"}, status_code=503)
        return {"status": "ok"}

    @api.get("/api/dashboard")
    def dashboard(days: int = 14, environment: int | None = None, screen: str | None = None,
                  user: User = require("viewer")):
        with db.begin() as session:
            result = stats.dashboard(session, days, environment, screen,
                                     machines=security.has_role(user, "runner"),
                                     healing_limit=config.healing_alarm_percent)
            ids = result.pop("recent_ids")
            found = {run.id: run for run in session.scalars(select(Run).where(Run.id.in_(ids)))}
            result["recent"] = [run_summary(found[key]) for key in ids]
        return result

    @api.get("/api/audit")
    def audit_log(user: User = require("admin")):
        with db.begin() as session:
            entries = session.scalars(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(200))
            return {"intact": audit.verify(session), "entries": [
                {"at": e.at.isoformat() + "Z", "actor": e.actor, "action": e.action,
                 "detail": e.detail} for e in entries]}

    return api

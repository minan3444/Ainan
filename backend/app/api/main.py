"""REST API ve dashboard. Her uç nokta en az bir rol ister."""
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware
from yaml import YAMLError

from app.adapters import audit, repository, security
from app.adapters.db import AuditEntry, Environment, Run, Test, User, now
from app.adapters.logs import log

STATIC = Path(__file__).parent / "static"
COOKIE = "tap_session"
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class Credentials(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


class TestSource(BaseModel):
    source: str = Field(max_length=50_000)


class RunRequest(BaseModel):
    test_id: int
    environment_id: int


def run_summary(run: Run) -> dict:
    seconds = (run.finished_at - run.created_at).total_seconds() if run.finished_at else None
    return {"id": run.id, "status": run.status, "test_id": run.version.test_id,
            "test": run.version.test.name, "version": run.version.number,
            "environment": run.environment.name, "requested_by": run.requested_by,
            "created_at": run.created_at.isoformat() + "Z", "seconds": seconds}


def create_app(db: sessionmaker, artifacts: Path, allowed_hosts: list[str]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        started = time.perf_counter()
        # Başka siteden gönderilen istek bu başlığı ekleyemez (CSRF önlemi).
        if request.method not in ("GET", "HEAD") and request.headers.get("x-requested-with") != "tap":
            response = JSONResponse({"detail": "istek reddedildi"}, status_code=403)
        else:
            response = await call_next(request)
        response.headers.update(HEADERS)
        if request.url.path.startswith("/api/"):
            log.info("http_request", extra={"data": {
                "method": request.method, "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000)}})
        return response

    def require(minimum: str):
        def check(request: Request) -> User:
            with db.begin() as session:
                user = security.session_user(session, request.cookies.get(COOKIE))
                if not user:
                    raise HTTPException(401, "giriş gerekli")
                if not security.has_role(user, minimum):
                    raise HTTPException(403, "bu işlem için yetkiniz yok")
                session.expunge(user)
                return user
        return Depends(check)

    @app.exception_handler(LookupError)
    async def not_found(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.post("/api/login")
    def login(body: Credentials, request: Request, response: Response):
        with db.begin() as session:
            token = security.login(session, body.username, body.password)
            audit.record(session, body.username, "login.ok" if token else "login.failed")
        if not token:  # hata, kayıt yazıldıktan sonra fırlatılır
            raise HTTPException(401, "kullanıcı adı veya parola hatalı")
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https")
        return {"ok": True}

    @app.post("/api/logout")
    def logout(request: Request, response: Response, user: User = require("viewer")):
        with db.begin() as session:
            security.logout(session, request.cookies[COOKIE])
            audit.record(session, user.username, "logout")
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/api/me")
    def me(user: User = require("viewer")):
        return {"username": user.username, "role": user.role}

    @app.get("/api/dashboard")
    def dashboard(user: User = require("viewer")):
        since = now() - timedelta(days=13)
        with db.begin() as session:
            recent = session.scalars(select(Run).order_by(Run.created_at.desc()).limit(10)).all()
            window = session.execute(select(Run.created_at, Run.status)
                                     .where(Run.created_at >= since.replace(hour=0, minute=0))).all()
            days = Counter((at.date(), status) for at, status in window)
            totals = Counter(status for _, status in window)
            finished = totals["passed"] + totals["failed"] + totals["error"]
            return {
                "tests": session.scalar(select(func.count(Test.id))),
                "runs": len(window),
                "pass_rate": round(100 * totals["passed"] / finished) if finished else None,
                "failed": totals["failed"] + totals["error"],
                "trend": [{"day": str(day), "passed": days[day, "passed"],
                           "failed": days[day, "failed"] + days[day, "error"]}
                          for day in (since.date() + timedelta(days=i) for i in range(14))],
                "recent": [run_summary(run) for run in recent],
            }

    @app.get("/api/environments")
    def environments(user: User = require("viewer")):
        with db.begin() as session:
            return [{"id": e.id, "name": e.name} for e in session.scalars(select(Environment))]

    @app.get("/api/tests")
    def tests(user: User = require("viewer")):
        with db.begin() as session:
            return [{"id": t.id, "name": t.name, "version": t.versions[-1].number,
                     "updated_by": t.versions[-1].created_by,
                     "updated_at": t.versions[-1].created_at.isoformat() + "Z"}
                    for t in session.scalars(select(Test).order_by(Test.name))]

    @app.get("/api/tests/{test_id}")
    def test_detail(test_id: int, user: User = require("viewer")):
        with db.begin() as session:
            test = session.get(Test, test_id)
            if not test:
                raise LookupError("test bulunamadı")
            return {"id": test.id, "name": test.name, "version": test.versions[-1].number,
                    "source": test.versions[-1].source}

    def save(body: TestSource, user: User, test_id: int | None):
        try:
            with db.begin() as session:
                return {"id": repository.save_test(session, body.source, user.username, test_id).id}
        except ValidationError as exc:
            raise HTTPException(422, "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())) from None
        except (ValueError, YAMLError) as exc:
            raise HTTPException(422, str(exc).splitlines()[0]) from None

    @app.post("/api/tests", status_code=201)
    def create_test(body: TestSource, user: User = require("designer")):
        return save(body, user, None)

    @app.put("/api/tests/{test_id}")
    def update_test(test_id: int, body: TestSource, user: User = require("designer")):
        return save(body, user, test_id)

    @app.post("/api/runs", status_code=202)
    def create_run(body: RunRequest, user: User = require("runner")):
        with db.begin() as session:
            run = repository.enqueue(session, body.test_id, body.environment_id, user.username)
            return {"id": run.id}

    @app.get("/api/runs/{job}")
    def run_detail(job: str, user: User = require("viewer")):
        with db.begin() as session:
            run = session.get(Run, job)
            if not run:
                raise LookupError("koşum bulunamadı")
            return {**run_summary(run), "error": run.error, "steps": [
                {"number": s.number, "description": s.description, "passed": s.passed,
                 "error": s.error, "screenshot": bool(s.screenshot)} for s in run.steps]}

    @app.get("/api/runs/{job}/steps/{number}/screenshot")
    def screenshot(job: str, number: int, user: User = require("viewer")):
        with db.begin() as session:
            run = session.get(Run, job)
            saved = next((s.screenshot for s in run.steps if s.number == number), None) if run else None
        if not saved or not Path(saved).resolve().is_relative_to(artifacts.resolve()) \
                or not Path(saved).is_file():
            raise LookupError("görüntü bulunamadı")
        return FileResponse(saved, media_type="image/png")

    @app.get("/api/audit")
    def audit_log(user: User = require("admin")):
        with db.begin() as session:
            entries = session.scalars(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(200))
            return {"intact": audit.verify(session), "entries": [
                {"at": e.at.isoformat() + "Z", "actor": e.actor, "action": e.action,
                 "detail": e.detail} for e in entries]}

    app.mount("/", StaticFiles(directory=STATIC, html=True, check_dir=False))
    return app

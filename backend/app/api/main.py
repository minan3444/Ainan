"""REST API ve dashboard. Her uç nokta en az bir rol ister."""
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload, sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware
from yaml import YAMLError

from app.adapters.access import audit, directory, scope, security
from app.adapters.assistant import ai
from app.adapters.ops import report
from app.adapters.persistence import planning as batches, repository, retention, stats
from app.adapters.persistence.db import AuditEntry, Batch, LlmSettings, Project, Run, Test, User
from app.adapters.ops.files import Config, load_yaml, to_yaml
from app.adapters.assistant.llm import LLMError
from app.adapters.running.runners import checks
from app.adapters.ops.logs import log
from app.adapters.access.vault import Vault
from app.api import allowlist, integrations, agents, devices, recording, manage, planning, drafting, healing
from app.api.throttle import LoginThrottle
from app.domain.failure import CAUSES, likely_cause
from app.domain.features import blocked
from app.domain.model import test_code
from app.adapters.connectors import integrations as integrations_store
from app.application.run_test import PRECONDITION
from tap_sdk import Registry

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
    project: str | None = Field(default=None, max_length=100)  # None: değiştirme, "": kaldır


class RunRequest(BaseModel):
    test_id: int
    environment_id: int
    target: str = Field(default="", max_length=100)
    show_browser: bool = False


class AiSettings(BaseModel):
    provider: str = Field(max_length=32)
    model: str = Field(min_length=1, max_length=100, pattern=r"^[\w.:\-]+$")
    base_url: str = Field(max_length=200)
    api_key: str = Field(default="", max_length=500)


class Approval(BaseModel):
    version: int


def approval(db_session, test: Test) -> str | None:
    if not db_session.info.get("four_eyes"):
        return None
    return "approved" if test.versions[-1].approved_by else "pending"


class Quarantine(BaseModel):
    days: int = Field(ge=0, le=90)
    reason: str = Field(default="", max_length=200)


class Cause(BaseModel):
    cause: str = Field(default="", max_length=100)  # boş: kural önerisine dön


class Conversion(BaseModel):
    source: str | None = Field(default=None, max_length=50_000)
    case: dict | None = None


def run_summary(run: Run) -> dict:
    return {"id": run.id, "status": run.status, "test_id": run.version.test_id,
            "test": run.version.test.name, "code": test_code(run.version.test_id), "priority": run.version.test.priority or "P2", "precondition": (run.error or "").startswith(PRECONDITION), "version": run.version.number,
            "environment": run.environment.name, "requested_by": run.requested_by,
            "row": None if run.data_row is None else run.data_row + 1,
            "healed": any(s.healed for s in run.steps), "tries": run.tries, "quarantined": run.quarantined, "platform": run.platform,
            "created_at": run.created_at.isoformat() + "Z", "seconds": stats.seconds(run)}


def create_app(db: sessionmaker, artifacts: Path, allowed_hosts: list[str],
               config: Config, vault: Vault, registry: Registry | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    if config.four_eyes:
        db.configure(info={"four_eyes": True})
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    throttle = LoginThrottle()
    config = integrations_store.apply_saved(db, config, vault)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        started = time.perf_counter()
        # Başka siteden gönderilen istek bu başlığı ekleyemez (CSRF önlemi).
        # /api/mcp çerez kullanmaz (yalnız anahtar), bu yüzden bu başlık istenmez.
        if request.method not in ("GET", "HEAD") and request.url.path != "/api/mcp" \
                and request.headers.get("x-requested-with") != "tap":
            response = JSONResponse({"detail": "istek reddedildi"}, status_code=403)
        elif blocked(request.url.path, config.features):
            response = JSONResponse({"detail": "bu özellik lisansınızda veya ayarınızda kapalı"}, status_code=403)
        else:
            response = await call_next(request)
        response.headers.update(HEADERS)
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        quiet = request.url.path == "/api/agent/poll" and response.status_code == 200
        if request.url.path.startswith("/api/") and not quiet:
            log.info("http_request", extra={"data": {
                "method": request.method, "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000)}})
        return response

    def require(minimum: str):
        def load(token: str | None):
            with db.begin() as session:
                user = security.session_user(session, token)
                if not user:
                    raise HTTPException(401, "giriş gerekli")
                if not security.has_role(user, minimum):
                    raise HTTPException(403, "bu işlem için yetkiniz yok")
                teams = security.team_ids(session, user.id)
                session.expunge(user)
                return user, teams

        # async: ekip kapsamı isteğin bağlamında kalsın ve uç noktaya taşınsın.
        async def check(request: Request) -> User:
            user, teams = await run_in_threadpool(load, request.cookies.get(COOKIE))
            selected = request.headers.get("x-project", "")
            scope.use(teams, int(selected) if selected.isdigit() else None, user.role == "admin")
            return user
        return Depends(check)

    @app.exception_handler(LookupError)
    async def not_found(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.post("/api/login")
    def login(body: Credentials, request: Request, response: Response):
        address = request.client.host if request.client else "?"
        if throttle.blocked(body.username, address):
            raise HTTPException(429, "çok fazla deneme; birkaç dakika sonra tekrar deneyin")
        use_ldap, found = False, None
        ldap = config.current_ldap()
        if ldap:
            with db.begin() as session:
                use_ldap = security.uses_directory(session, body.username)
        if use_ldap:  # ağ çağrısı veritabanı işlemi dışında: yavaş LDAP herkesi bekletmesin
            found = directory.authenticate(ldap, body.username, body.password,
                                           security.ROLES)
        with db.begin() as session:
            token = (security.directory_login(session, body.username, found) if use_ldap
                     else security.login(session, body.username, body.password))
            audit.record(session, body.username, "login.ok" if token else "login.failed")
        if not token:  # hata, kayıt yazıldıktan sonra fırlatılır
            throttle.failed(body.username, address)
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

    @app.get("/health")
    def health():
        """İzleme araçları için (girişsiz): yalnız "ayakta mı"; sürüm veya ayrıntı vermez."""
        try:
            with db.begin() as session:
                session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse({"status": "down"}, status_code=503)
        return {"status": "ok"}

    @app.get("/api/me")
    def me(user: User = require("viewer")):
        with db.begin() as session:
            mine = security.team_ids(session, user.id)
            query = select(Project).order_by(Project.name)
            if user.role != "admin":
                query = query.where(Project.id.in_(mine))
            teams = [{"id": p.id, "name": p.name} for p in session.scalars(query)]
        return {"username": user.username, "role": user.role, "teams": teams,
                "features": sorted(config.features)}

    @app.get("/api/dashboard")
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

    @app.get("/api/tests")
    def tests(user: User = require("viewer")):
        with db.begin() as session:
            return [{"id": t.id, "code": test_code(t.id), "priority": t.priority or "P2", "platform": t.platform or "web", "team_id": t.project_id, "quarantined": repository.quarantined(t), "name": t.name, "screen": t.screen, "tags": t.tags,
                     "project_id": t.product_id, "project": t.product.name if t.product else "",
                     "version": t.versions[-1].number, "approval": approval(session, t),
                     "updated_by": t.versions[-1].created_by,
                     "updated_at": t.versions[-1].created_at.isoformat() + "Z"}
                    for t in session.scalars(select(Test).options(selectinload(Test.versions))
                                             .order_by(Test.screen, Test.name))]

    @app.get("/api/tests/{test_id}")
    def test_detail(test_id: int, user: User = require("viewer")):
        with db.begin() as session:
            test = session.get(Test, test_id)
            if not test:
                raise LookupError("test bulunamadı")
            return {"id": test.id, "code": test_code(test.id), "name": test.name, "version": test.versions[-1].number,
                    "project": test.product.name if test.product else "",
                    "quarantine": {"allowed_days": config.quarantine_days, "reason": test.quarantine_reason,
                                   "until": test.quarantine_until if repository.quarantined(test) else None},
                    "approval": approval(session, test),
                    "source": test.versions[-1].source,
                    "case": load_yaml(test.versions[-1].source)}

    @app.put("/api/tests/{test_id}/quarantine")
    def quarantine(test_id: int, body: Quarantine, user: User = require("admin")):
        try:
            with db.begin() as session:
                test = repository.quarantine(session, user.username, test_id, body.days, body.reason,
                                             config.quarantine_days)
                return {"until": test.quarantine_until}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post("/api/convert")
    def convert(body: Conversion, user: User = require("viewer")):
        """Form görünümü ↔ YAML. Doğrulama kayıt sırasında yapılır."""
        try:
            if body.case is not None:
                # boş ön koşul / temizlik bölümleri YAML'a yazılmaz
                return {"source": to_yaml({k: v for k, v in body.case.items() if v != [] or k not in ("setup", "teardown")})}
            return {"case": load_yaml(body.source or "")}
        except (ValueError, YAMLError):
            raise HTTPException(422, "YAML okunamadı") from None

    def save(body: TestSource, user: User, test_id: int | None):
        try:
            with db.begin() as session:
                return {"id": repository.save_test(session, body.source, user.username, test_id, body.project).id}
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

    @app.post("/api/tests/{test_id}/approve")
    def approve(test_id: int, body: Approval, user: User = require("designer")):
        try:
            with db.begin() as session:
                repository.approve(session, user.username, test_id, body.version)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    @app.post("/api/runs", status_code=202)
    def create_run(body: RunRequest, user: User = require("runner")):
        try:
            with db.begin() as session:
                runs, batch = batches.start_test(session, user.username, body.test_id,
                                                 body.environment_id, body.target, body.show_browser)
                return {"id": runs[0].id, "batch_id": batch.id if batch else None}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/runs/{job}")
    def run_detail(job: str, user: User = require("viewer")):
        with db.begin() as session:
            run = session.get(Run, job)
            if not run:
                raise LookupError("koşum bulunamadı")
            cause = likely_cause(run.status, [run.error, *(s.error for s in run.steps if not s.passed)],
                                 run.tries)
            return {**run_summary(run), "error": run.error, "cause": run.cause or cause,
                    "cause_by_user": bool(run.cause), "causes": list(CAUSES), "steps": [
                {"number": s.number, "description": s.description, "passed": s.passed,
                 "error": s.error, "screenshot": bool(s.screenshot), "healed": s.healed,
                 "evidence": s.evidence, "can_suggest": bool(not s.passed and s.page and s.target)}
                for s in run.steps]}

    # Silme geri alınamaz; yalnız yönetici yapar ve denetim kaydına yazılır.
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

    @app.delete("/api/runs/{job}")
    def delete_run(job: str, user: User = require("admin")):
        return delete_runs(user, lambda session: session.scalars(select(Run).where(Run.id == job)).all())

    @app.delete("/api/batches/{batch_id}")
    def delete_batch(batch_id: str, user: User = require("admin")):
        def find(session):
            batch = session.scalar(select(Batch).where(Batch.id == batch_id))
            return session.scalars(select(Run).where(Run.batch_id == batch.id)).all() if batch else []
        return delete_runs(user, find)

    @app.put("/api/runs/{job}/cause")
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

    @app.get("/api/runs/{job}/steps/{number}/screenshot")
    def screenshot(job: str, number: int, user: User = require("viewer")):
        with db.begin() as session:
            run = session.get(Run, job)
            saved = next((s.screenshot for s in run.steps if s.number == number), None) if run else None
        if not saved or not Path(saved).resolve().is_relative_to(artifacts.resolve()) \
                or not Path(saved).is_file():
            raise LookupError("görüntü bulunamadı")
        return FileResponse(saved, media_type="image/png")

    @app.post("/api/runs/{job}/steps/{number}/baseline")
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

    @app.get("/api/runs/{job}/report.html")
    def run_report(job: str, user: User = require("viewer")):
        return report_file(user, run_id=job)

    @app.get("/api/batches/{batch_id}/report.html")
    def batch_report(batch_id: str, user: User = require("viewer")):
        return report_file(user, batch_id=batch_id)

    @app.get("/api/audit")
    def audit_log(user: User = require("admin")):
        with db.begin() as session:
            entries = session.scalars(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(200))
            return {"intact": audit.verify(session), "entries": [
                {"at": e.at.isoformat() + "Z", "actor": e.actor, "action": e.action,
                 "detail": e.detail} for e in entries]}

    @app.exception_handler(LLMError)
    async def ai_failed(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, exc):  # girilen değerler (ör. API anahtarı) geri yansıtılmaz
        fields = ", ".join(str(e["loc"][-1]) for e in exc.errors())
        return JSONResponse({"detail": f"geçersiz alan: {fields}"}, status_code=422)

    @app.get("/api/settings/ai")
    def read_ai_settings(user: User = require("admin")):
        with db.begin() as session:
            s = session.get(LlmSettings, 1)
            current = {"provider": s.provider, "model": s.model, "base_url": s.base_url,
                       "has_key": bool(s.api_key)} if s else None
        return {"current": current, "allowed_urls": config.llm_allowed_urls}

    @app.put("/api/settings/ai")
    def write_ai_settings(body: AiSettings, user: User = require("admin")):
        try:
            with db.begin() as session:
                ai.save_settings(session, vault, config.llm_allowed_urls, user.username,
                                 **body.model_dump())
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    def provider():
        try:
            with db.begin() as session:
                return ai.load_provider(session, vault, config.llm_allowed_urls, config.llm_ca_file)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post("/api/settings/ai/test")
    def test_ai(user: User = require("admin")):
        provider().complete("Kısa cevap ver.", "Yalnızca TAMAM yaz.")
        return {"ok": True}

    app.state.recordings = recording.Store()
    app.include_router(recording.router(db, require, config, artifacts, app.state.recordings))
    app.include_router(planning.router(db, require, run_summary))
    app.include_router(healing.router(db, require, provider))
    app.include_router(drafting.router(db, require, provider, config, artifacts))
    app.include_router(devices.router(db, require, config))
    app.include_router(agents.router(db, require, config, artifacts, registry, app.state.recordings))
    app.include_router(manage.router(db, require, COOKIE))
    app.include_router(integrations.router(db, require, config, vault))
    app.include_router(allowlist.router(db, require, config))
    app.mount("/", StaticFiles(directory=STATIC, html=True, check_dir=False))
    return app

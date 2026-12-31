"""REST API ve dashboard. Her uç nokta en az bir rol ister."""
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.adapters.access.vault import Vault
from app.adapters.assistant.llm import LLMError
from app.adapters.connectors import integrations as integrations_store
from app.adapters.ops.config import Config
from app.adapters.ops.logs import log
from app.api import (agents, ai_settings, allowlist, auth, cases, datasources, devices, drafting, healing,
                     integrations, manage, monitoring, planning, recording, runs)
from app.api.throttle import BodyLimit
from app.api.views import run_summary
from app.domain.features import blocked
from tap_sdk import Registry


STATIC = Path(__file__).parent / "static"
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def create_app(db: sessionmaker, artifacts: Path, allowed_hosts: list[str],
               config: Config, vault: Vault, registry: Registry | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    if config.four_eyes:
        db.configure(info={"four_eyes": True})
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    config = integrations_store.apply_saved(db, config, vault)
    app.add_middleware(BodyLimit, limit=config.max_request_mb * 1_000_000)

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

    @app.exception_handler(LookupError)
    async def not_found(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(LLMError)
    async def ai_failed(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, exc):  # girilen değerler (ör. API anahtarı) geri yansıtılmaz
        fields = ", ".join(str(e["loc"][-1]) for e in exc.errors())
        return JSONResponse({"detail": f"geçersiz alan: {fields}"}, status_code=422)

    require = auth.requirer(db)
    provider = ai_settings.provider_loader(db, config, vault)
    app.state.recordings = recording.Store()
    app.include_router(auth.router(db, require, config))
    app.include_router(monitoring.router(db, require, config))
    app.include_router(cases.router(db, require, config, artifacts))
    app.include_router(runs.router(db, require, config, artifacts))
    app.include_router(ai_settings.router(db, require, config, vault, provider))
    app.include_router(recording.router(db, require, config, artifacts, app.state.recordings))
    app.include_router(planning.router(db, require, run_summary, config))
    app.include_router(healing.router(db, require, provider))
    app.include_router(drafting.router(db, require, provider, config, artifacts))
    app.include_router(devices.router(db, require, config))
    app.include_router(agents.router(db, require, config, artifacts, registry, app.state.recordings, vault))
    app.include_router(datasources.router(db, require, vault))
    app.include_router(manage.router(db, require, auth.COOKIE, config))
    app.include_router(integrations.router(db, require, config, vault))
    app.include_router(allowlist.router(db, require, config))
    app.mount("/", StaticFiles(directory=STATIC, html=True, check_dir=False))
    return app

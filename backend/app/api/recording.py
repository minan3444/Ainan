"""Uygulama içinden kayıt: web (tarayıcı bu bilgisayarda veya ajanda açılır) ve mobil (cihaz ekranı).

Kayıtlar yalnız bellekte durur; yazılan değerler veritabanına veya loga girmez. Bir kaydı yalnız
başlatan kullanıcı görür.
"""
import base64
import dataclasses
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters.access import audit
from app.adapters.persistence import inventory, repository
from app.adapters.persistence.db import Agent, Environment, Product, User
from app.adapters.ops.config import Config
from app.adapters.ops.files import load_yaml
from app.adapters.ops.logs import log, redact
from app.adapters.running.mobile_recorder import MobileRecording
from app.adapters.running.recorder import record, to_yaml
from app.adapters.running.recordings import Store, WebJob
from app.adapters.running.runners.mobile import DriverError
from app.domain.model import TestCase

SEEN_SECONDS = 60
LOOPBACK = ("127.0.0.1", "::1", "testclient")


class WebStart(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    environment_id: int
    project_id: int | None = None   # projenin o ortam için adresi varsa {{base_url}} odur
    target: str = Field(default="", max_length=100)  # "" = sunucunun çalıştığı bilgisayar


class MobileStart(BaseModel):
    device: str = Field(min_length=1, max_length=100)
    environment_id: int


class MobileAct(BaseModel):
    kind: Literal["tap", "type", "assert", "swipe", "back", "undo", "refresh"]
    x: float = Field(default=0, ge=0, le=1)
    y: float = Field(default=0, ge=0, le=1)
    value: str = Field(default="", max_length=1000)
    secret: str = Field(default="", max_length=100)


class Finish(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class AgentResult(BaseModel):
    source: str | None = Field(default=None, max_length=200_000)
    error: str | None = Field(default=None, max_length=500)


def router(db: sessionmaker, require: Callable, config: Config, artifacts: Path,
           store: Store) -> APIRouter:
    routes = APIRouter(prefix="/api/record")

    def is_local(request: Request) -> bool:
        """Tarayıcı sunucunun ekranında açılır; yalnız o bilgisayardan istenebilir."""
        return (config.local_recording and request.client is not None
                and request.client.host in LOOPBACK and "x-forwarded-for" not in request.headers)

    def environment(environment_id: int, project_id: int | None = None) -> dict:
        with db.begin() as session:
            found = session.get(Environment, environment_id)
            if not found:
                raise LookupError("ortam bulunamadı")
            product = project_id and session.scalar(select(Product).where(Product.id == project_id))
            if project_id and not product:
                raise LookupError("proje bulunamadı")
            return repository.environment_variables(found, product, config.variables)

    def recording_agents(session) -> list[str]:
        query = select(Agent).where(Agent.kind == "agent", Agent.active).order_by(Agent.name)
        return [a.name for a in session.scalars(query) if "record" in (a.platforms or "").split(",")]

    def note(user: User, action: str, **detail):
        with db.begin() as session:
            audit.record(session, user.username, action, **detail)

    @routes.get("/options")
    def options(request: Request, user: User = require("designer")):
        everything = inventory.effective(db, config).devices
        state = inventory.states(everything)
        with db.begin() as session:
            names = recording_agents(session)
        return {"local": is_local(request), "agents": names, "secrets": sorted(config.secrets.bindings),
                "devices": [{"name": d.name, "platform": d.platform, "state": state[d.name]}
                            for d in everything]}

    # --- web ---
    @routes.post("/web", status_code=201)
    def start_web(body: WebStart, request: Request, user: User = require("designer")):
        base = str(environment(body.environment_id, body.project_id).get("base_url", ""))
        url = body.url.replace("{{base_url}}", base)
        if not config.policy.allows(url) or urlsplit(url).scheme not in ("http", "https", "file"):
            raise HTTPException(422, "adres izin listesinde değil (config/tap.yaml)")
        with db.begin() as session:
            known = recording_agents(session)
        if body.target and body.target not in known:
            raise HTTPException(422, "bu makine kayda açık değil (tap agent --record)")
        if not body.target and not is_local(request):
            raise HTTPException(422, "sunucudan başka bilgisayardasınız: kayda açık makinenizi seçin")
        job = WebJob(user.id, url, base, body.target)
        try:
            key = store.add_web(job)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        note(user, "record.web", target=body.target or "sunucu")
        if not body.target:
            job.status = "recording"

            def run():
                try:
                    source = record(config, url, "Kaydedilen senaryo", artifacts / "record")
                    store.finish_web(key, source, None)
                except Exception as exc:  # iş parçacığı sessizce ölmesin
                    log.exception("record_error")
                    store.finish_web(key, None, redact((str(exc).splitlines() or [type(exc).__name__])[0]))

            threading.Thread(target=run, daemon=True).start()
        return {"id": key}

    def own_web(key: str, user: User) -> WebJob:
        job = store.web.get(key)
        if not job or job.owner != user.id:
            raise LookupError("kayıt bulunamadı")
        return job

    @routes.get("/web/{key}")
    def web_status(key: str, user: User = require("designer")):
        job = own_web(key, user)
        case = load_yaml(job.source) if job.status == "done" else None
        return {"status": job.status, "case": case, "error": job.error}

    @routes.delete("/web/{key}")
    def cancel_web(key: str, user: User = require("designer")):
        own_web(key, user)
        store.web.pop(key, None)
        return {"ok": True}

    # --- mobil ---
    def view(key: str, session: MobileRecording) -> dict:
        return {"id": key, "steps": session.steps, "platform": session.platform}

    def guarded(action):
        try:
            return action()
        except (DriverError, PermissionError) as exc:
            raise HTTPException(422, redact(str(exc).splitlines()[0])) from None
        except httpx.HTTPError:
            raise HTTPException(502, "cihaz sunucusuna (Appium) ulaşılamadı") from None

    def own_mobile(key: str, user: User) -> MobileRecording:
        entry = store.mobile.get(key)
        if not entry or entry[0] != user.id:
            raise LookupError("kayıt bulunamadı (uzun süre işlem yapılmadıysa kapanır)")
        store.keep_alive(key, user.id, entry[1])
        return entry[1]

    @routes.post("/mobile", status_code=201)
    def start_mobile(body: MobileStart, user: User = require("designer")):
        device = next((d for d in inventory.effective(db, config).devices if d.name == body.device), None)
        if not device:
            raise LookupError("cihaz bulunamadı")
        if any(owner == user.id for owner, _, _ in store.mobile.values()):
            for key, (owner, _, _) in list(store.mobile.items()):
                if owner == user.id:
                    store.drop_mobile(key)  # sayfa yenilenmiş olabilir
        local = dataclasses.replace(config, variables=environment(body.environment_id))
        try:
            session = guarded(lambda: MobileRecording(local, device, artifacts / "record"))
        except LookupError:
            raise HTTPException(409, "cihaz şu an kullanımda") from None
        key = uuid.uuid4().hex
        store.keep_alive(key, user.id, session)
        note(user, "record.mobile", device=device.name)
        return view(key, session)

    @routes.get("/mobile/{key}/screen")
    def screen(key: str, user: User = require("designer")):
        session = own_mobile(key, user)
        return Response(base64.b64decode(guarded(session.screenshot)), media_type="image/png")

    @routes.post("/mobile/{key}/act")
    def act(key: str, body: MobileAct, user: User = require("designer")):
        session = own_mobile(key, user)
        if body.kind == "undo":
            del session.steps[-1:]  # yalnız listeden çıkar; cihazdaki işlem geri alınmaz
        elif body.kind != "refresh":
            guarded(lambda: session.act(body.kind, body.x, body.y, body.value, body.secret))
        return view(key, session)

    @routes.post("/mobile/{key}/finish")
    def finish(key: str, body: Finish, user: User = require("designer")):
        session = own_mobile(key, user)
        case = {"name": body.name, "platform": session.platform, "steps": session.steps}
        try:
            TestCase.model_validate(case)
        except ValueError:
            raise HTTPException(422, "en az bir doğrulama adımı ekleyin (Doğrula)") from None
        store.drop_mobile(key)
        return {"case": case, "source": to_yaml(case)}

    @routes.delete("/mobile/{key}")
    def cancel_mobile(key: str, user: User = require("designer")):
        own_mobile(key, user)
        store.drop_mobile(key)
        return {"ok": True}

    return routes

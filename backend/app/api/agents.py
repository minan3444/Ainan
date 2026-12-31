"""Uzak makine, pipeline anahtarı ve pipeline uç noktaları."""
import base64
import binascii
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from starlette.concurrency import run_in_threadpool

from app.adapters.access.vault import Vault
from app.adapters.persistence import datasources
from app.adapters.access import scope
from app.adapters.connectors import notify, plugins
from app.adapters.ops import report
from app.adapters.persistence import planning
from app.adapters.running import agents
from app.adapters.persistence.db import Agent, Batch, Plan, Run, User
from app.adapters.ops.config import Config
from app.api import mcp
from app.adapters.running.recordings import Store
from app.api.recording import AgentResult
from app.domain.model import StepResult
from tap_sdk import Registry


class AgentBody(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[\w .\-]+$")
    kind: str = Field(max_length=10)
    group: str = Field(default="", max_length=100, pattern=r"^[\w .\-]*$")
    team_id: int | None = None


class AgentUpdate(BaseModel):
    group: str = Field(default="", max_length=100, pattern=r"^[\w .\-]*$")
    active: bool = True


class PollBody(BaseModel):
    platforms: list[Literal["web", "android", "ios"]] = Field(default=["web"], max_length=3)
    browsers: list[Literal["chrome", "msedge"]] = Field(default=[], max_length=2)
    record: bool = False  # ajan --record ile başlatıldı


class StepBody(BaseModel):
    number: int = Field(ge=1, le=1000)
    description: str = Field(max_length=2000)
    passed: bool
    error: str | None = Field(default=None, max_length=4000)
    healed: str | None = Field(default=None, max_length=500)
    evidence: str | None = Field(default=None, max_length=4000)
    image: str | None = Field(default=None, max_length=7_000_000)


class FinishBody(BaseModel):
    status: str = Field(pattern=r"^(passed|failed|error|cancelled)$")
    error: str | None = Field(default=None, max_length=4000)
    learned: dict[str, dict] = Field(default={}, max_length=1000)
    tries: int = Field(default=1, ge=1, le=4)


class QueryBody(BaseModel):
    number: int = Field(ge=1, le=10_000)
    source: str = Field(max_length=60)
    value: str = Field(max_length=20_000)


class PipelineRun(BaseModel):
    plan: str = Field(min_length=1, max_length=100)


def router(db: sessionmaker, require: Callable, config: Config, artifacts: Path,
           registry: Registry | None = None, recordings: Store | None = None,
           vault: Vault | None = None) -> APIRouter:
    routes = APIRouter(prefix="/api")

    def bearer(kind: str):
        def load(token: str) -> Agent:
            with db.begin() as session:
                agent = agents.authenticate(session, token, kind) if token else None
                if not agent:
                    raise HTTPException(401, "geçersiz anahtar")
                session.flush()
                session.expunge(agent)
                return agent

        async def check(request: Request) -> Agent:
            scheme, _, token = request.headers.get("authorization", "").partition(" ")
            agent = await run_in_threadpool(load, token if scheme.lower() == "bearer" else "")
            if agent.kind == agents.PIPELINE:  # yalnız anahtarın ekibi görünür
                scope.use((agent.project_id,), agent.project_id, False)
            return agent
        return Depends(check)

    def act(action, *args):
        try:
            with db.begin() as session:
                return action(session, *args)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    # --- yönetim (oturum açmış kullanıcı) ---
    @routes.get("/agents")
    def listing(user: User = require("admin")):
        with db.begin() as session:
            stamp = lambda at: at.isoformat() + "Z" if at else None
            return [{"id": a.id, "name": a.name, "kind": a.kind, "group": a.group,
                     "active": a.active, "team_id": a.project_id, "platforms": a.platforms or "",
                     "last_seen": stamp(a.last_seen), "expires_at": stamp(a.expires_at)}
                    for a in session.scalars(select(Agent).order_by(Agent.name))]

    @routes.post("/agents", status_code=201)
    def create(body: AgentBody, user: User = require("admin")):
        def add(session):
            agent, token = agents.create(session, user.username, body.name, body.kind,
                                         body.group, body.team_id)
            return {"id": agent.id, "token": token}  # anahtar bir daha gösterilmez
        return act(add)

    @routes.put("/agents/{agent_id}")
    def change(agent_id: int, body: AgentUpdate, user: User = require("admin")):
        act(agents.update, user.username, agent_id, body.group, body.active)
        return {"ok": True}

    @routes.get("/targets")
    def targets(user: User = require("viewer")):
        with db.begin() as session:
            return agents.targets(session)

    # --- ajan ---
    @routes.post("/agent/poll")
    def poll(body: PollBody | None = None, agent: Agent = bearer(agents.AGENT)):
        body = body or PollBody()
        # Kayıt bekliyorsa aynı turda iş verilmez: kayıt uzun sürer, işin süresi dolardı.
        if body.record and recordings and (found := recordings.next_for_agent(agent.name)):
            key, wanted = found
            return {"job": None, "record": {"id": key, "url": wanted.url}}
        return {"job": act(agents.take_job, agent, config, body.platforms, body.record,
                           body.browsers)}

    @routes.post("/agent/recordings/{key}")
    def recorded(key: str, body: AgentResult, agent: Agent = bearer(agents.AGENT)):
        job = recordings.web.get(key) if recordings else None
        if not job or job.target != agent.name:  # yalnız kendisine verilen kayıt
            raise LookupError("kayıt bulunamadı")
        recordings.finish_web(key, body.source, body.error)
        return {"ok": True}

    @routes.post("/agent/jobs/{job}/heartbeat")
    def heartbeat(job: str, agent: Agent = bearer(agents.AGENT)):
        act(agents.heartbeat, agent, job)
        return {"ok": True}

    @routes.post("/agent/jobs/{job}/steps")
    def step(job: str, body: StepBody, agent: Agent = bearer(agents.AGENT)):
        try:
            image = base64.b64decode(body.image, validate=True) if body.image else None
        except binascii.Error:
            raise HTTPException(422, "geçersiz görüntü") from None
        result = StepResult(**body.model_dump(exclude={"image"}))
        cancel = act(agents.save_step, agent, job, result, image, artifacts)
        return {"ok": True, "cancel": cancel}

    @routes.post("/agent/jobs/{job}/query")
    def query(job: str, body: QueryBody, agent: Agent = bearer(agents.AGENT)):
        team, source, sql = act(agents.query_of, agent, job, body.number, body.source, body.value, config)
        try:
            return {"value": datasources.query(db, vault, team, source, sql)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @routes.post("/agent/jobs/{job}/finish")
    def finish(job: str, body: FinishBody, agent: Agent = bearer(agents.AGENT)):
        event = act(agents.finish, agent, job, body.status, body.error, body.learned, body.tries)
        plugins.run_finished(registry, event)
        notify.batch_finished(db, config, event.batch_id)
        return {"ok": True}

    # --- pipeline ---
    @routes.post("/pipeline/runs", status_code=202)
    def start(body: PipelineRun, key: Agent = bearer(agents.PIPELINE)):
        def run(session):
            plan = session.scalar(select(Plan).where(Plan.name == body.plan))
            if not plan:
                raise LookupError("plan bulunamadı")
            batch = planning.run_plan(session, f"pipeline:{key.name}", plan.id)
            return {"batch_id": batch.id}
        return act(run)

    def batch_status(session, batch_id: str) -> dict:
        batch = session.get(Batch, batch_id)
        if not batch:
            raise LookupError("koşum grubu bulunamadı")
        runs = list(session.scalars(select(Run).where(Run.batch_id == batch_id)))
        statuses = [r.status for r in runs]
        skipped = list(batch.skipped or [])
        done = not {"queued", "running", "cancelling"} & set(statuses)
        return {"done": done, "total": len(statuses), "passed": statuses.count("passed"),
                "skipped": skipped,
                "ok": done and report.passes(runs, skipped),
                "quarantined": sum(r.quarantined and r.status != "passed" for r in runs),
                "junit": report.junit(session, batch_id) if done else None}

    @routes.get("/pipeline/runs/{batch_id}")
    def result(batch_id: str, key: Agent = bearer(agents.PIPELINE)):
        with db.begin() as session:
            return batch_status(session, batch_id)

    @routes.get("/mcp")
    def mcp_stream():
        # Sunucudan istemciye akış yok; MCP standardı bu durumda 405 ister.
        return Response(status_code=405, headers={"Allow": "POST"})

    # --- MCP (dış yapay zekâ asistanları), pipeline anahtarıyla ---
    @routes.post("/mcp")
    def mcp_message(message: dict, request: Request, key: Agent = bearer(agents.PIPELINE)):
        if request.headers.get("origin"):  # tarayıcıdan çağrılmaz (DNS rebinding önlemi)
            raise HTTPException(403, "istek reddedildi")
        reply = mcp.respond(act, f"mcp:{key.name}", batch_status, message)
        return Response(status_code=202) if reply is None else reply

    return routes

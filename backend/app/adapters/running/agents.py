"""Uzak makineler ve pipeline anahtarları; uzak işin teslimi ve sonucu.

Anahtar yalnız oluşturulduğunda görünür; veritabanında özeti (SHA-256) durur.
"""
import hashlib
import secrets
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.access import audit
from app.adapters.persistence import library, repository
from app.adapters.running import browsers as local
from app.adapters.persistence.db import Agent, Locator, Project, Run, now
from app.adapters.ops.config import Config
from app.adapters.running.execution import job_test, step_at
from app.domain.model import StepResult
from tap_sdk import RunFinished

AGENT, PIPELINE = "agent", "pipeline"
PIPELINE_DAYS = 365
PNG = b"\x89PNG\r\n\x1a\n"
MAX_IMAGE = 5_000_000
BROWSER_NAMES = {"chrome": "Chrome", "msedge": "Edge"}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create(db: Session, actor: str, name: str, kind: str, group: str = "",
           project_id: int | None = None) -> tuple[Agent, str]:
    """(kayıt, anahtar). Pipeline anahtarı tek ekibe aittir ve süresi dolar."""
    name, group = name.strip(), group.strip()
    if kind not in (AGENT, PIPELINE) or not name:
        raise ValueError("ad ve tür gerekli")
    if kind == PIPELINE and not (project_id and db.get(Project, project_id)):
        raise ValueError("pipeline anahtarı için ekip seçin")
    if db.scalar(select(Agent).where(Agent.name == name)):
        raise ValueError("bu ad zaten kullanılıyor")
    token = secrets.token_urlsafe(32)
    agent = Agent(name=name, kind=kind, group=group if kind == AGENT else "",
                  project_id=project_id if kind == PIPELINE else None, token_hash=_hash(token),
                  expires_at=now() + timedelta(days=PIPELINE_DAYS) if kind == PIPELINE else None)
    db.add(agent)
    db.flush()
    audit.record(db, actor, "agent.created", name=name, kind=kind)
    return agent, token


def update(db: Session, actor: str, agent_id: int, group: str, active: bool) -> Agent:
    agent = db.get(Agent, agent_id)
    if not agent:
        raise LookupError("makine bulunamadı")
    agent.group, agent.active = group.strip() if agent.kind == AGENT else "", active
    audit.record(db, actor, "agent.changed", name=agent.name, active=active, group=agent.group)
    return agent


def authenticate(db: Session, token: str, kind: str) -> Agent | None:
    agent = db.scalar(select(Agent).where(Agent.token_hash == _hash(token)))
    if not agent or agent.kind != kind or not agent.active:
        return None
    if agent.expires_at and agent.expires_at <= now():
        return None
    agent.last_seen = now()
    return agent


def targets(db: Session) -> list[str]:
    """Koşum için seçilebilecek makine ve grup adları."""
    query = select(Agent).where(Agent.kind == AGENT, Agent.active)
    return sorted({value for a in db.scalars(query) for value in (a.name, a.group) if value})


def check_target(db: Session, target: str) -> None:
    if target and target not in targets(db):
        raise ValueError(f"makine veya grup yok: {target}")


def browser_warning(db: Session, config: Config, runs: list) -> str:
    """Sırada bekleyen koşumun istediği tarayıcı hiçbir makinede yoksa uyarı metni."""
    wanted = {(run.browser, run.target or "") for run in runs if run.status == "queued" and run.browser}
    if not wanted:
        return ""
    machines = db.scalars(select(Agent).where(Agent.kind == AGENT, Agent.active)).all()
    here = local.installed() if config.server_runs else []
    missing = sorted({BROWSER_NAMES[browser] for browser, target in wanted
                      if not (not target and browser in here)
                      and not any(target in ("", a.name, a.group) and browser in (a.platforms or "").split(",")
                                  for a in machines)})
    if not missing:
        return ""
    return (f"{', '.join(missing)} kurulu olduğunu bildiren bir makine yok; koşum bekliyor. "
            "Tarayıcıyı bir makineye kurun veya koşumu durdurup başka tarayıcı seçin.")


def take_job(db: Session, agent: Agent, config: Config,
             platforms: list[str], record: bool = False,
             browsers: list[str] | None = None) -> dict | None:
    db.get(Agent, agent.id).platforms = ",".join(platforms + ["record"] * record + (browsers or []))
    run = repository.claim_next(db, targets=("", agent.name, agent.group), agent_id=agent.id,
                                platforms=platforms, accounts=config.accounts, browsers=browsers)
    if not run:
        return None
    test_id = run.version.test_id
    return {**_definition(db, run, config), "id": run.id, "team": run.project_id, "visible": run.visible,
            "known": {item.step_key: item.saved for item in
                      db.scalars(select(Locator).where(Locator.test_id == test_id))}}


def _definition(db: Session, run: Run, config: Config) -> dict:
    """Testin kendisi: ajana verilen ile merkezin sorgu için yeniden okuduğu aynı olmalı."""
    source, row = repository.definition_of(db, run)
    return {"row": row, "source": source,
            "variables": repository.variables_of(run, config.variables),
            "blocks": library.block_steps(db, run.project_id),
            "account": repository.account_of(run, config.accounts)}


def query_of(db: Session, agent: Agent, job: str, number: int, source: str, sql: str,
             config: Config) -> tuple[int, str, str]:
    """Çalışan sorgu testin kayıtlı halinden okunur; ajanın gönderdiği yalnız aynı mı diye karşılaştırılır."""
    run = _own_job(db, agent, job)
    step = step_at(job_test(_definition(db, run, config)), number)
    if step.action != "db_value":
        raise ValueError("bu adım bir sorgu adımı değil")
    if (step.source, step.value) != (source, sql):
        raise ValueError("test koşum sırasında değişti; yeniden çalıştırın")
    return run.project_id, step.source, step.value


def _own_job(db: Session, agent: Agent, job: str) -> Run:
    """Ajan yalnız kendisine verilmiş ve hâlâ süren işe yazabilir."""
    run = db.get(Run, job)
    if not run or run.agent_id != agent.id or run.status not in ("running", "cancelling"):
        raise LookupError("iş bulunamadı")
    run.lease_until = now() + repository.LEASE
    return run


def heartbeat(db: Session, agent: Agent, job: str) -> None:
    _own_job(db, agent, job)


def save_step(db: Session, agent: Agent, job: str, result: StepResult, image: bytes | None,
              artifacts: Path) -> bool:
    """Döner: ajan durmalı mı (kullanıcı iptal istedi)."""
    run = _own_job(db, agent, job)
    saved = None
    if image:
        if not image.startswith(PNG) or len(image) > MAX_IMAGE:
            raise ValueError("geçersiz görüntü")
        # Yol tamamen sunucuda kurulur; ajandan yalnız adım numarası gelir.
        path = artifacts / run.id / f"step-{int(result.number)}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image)
        saved = str(path)
    repository.save_step(db, run.id, {**result.model_dump(), "screenshot": saved})
    return run.status == "cancelling"


def finish(db: Session, agent: Agent, job: str, status: str, error: str | None,
           learned: dict, tries: int) -> RunFinished:
    run = _own_job(db, agent, job)
    status = repository.finish(db, run.id, status, error, tries)
    if status == "passed":
        for step_key, saved in learned.items():
            db.merge(Locator(test_id=run.version.test_id, step_key=step_key[:64], saved=saved))
    return RunFinished(run.id, run.version.test.name, status, run.batch_id)

"""Ortam, adım bloğu ve kullanıcı kayıtları (denetim izi ile)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters import audit, security
from app.adapters.db import Block, Environment, User
from app.domain.model import Step


def _named(db: Session, model, item_id: int | None, name: str):
    item = model() if item_id is None else db.get(model, item_id)
    if not item:
        raise LookupError("kayıt bulunamadı")
    other = db.scalar(select(model).where(model.name == name))
    if other and other.id != item_id:
        raise ValueError("bu ad zaten kullanılıyor")
    item.name = name
    return item


def save_environment(db: Session, actor: str, environment_id: int | None, name: str,
                     variables: dict[str, str]) -> Environment:
    if not variables.get("base_url", "").startswith(("http://", "https://", "file://")):
        raise ValueError("base_url http(s) adresi olmalı")
    environment = _named(db, Environment, environment_id, name.strip())
    environment.variables = variables
    db.add(environment)
    db.flush()
    audit.record(db, actor, "environment.saved", environment_id=environment.id,
                 base_url=variables["base_url"])
    return environment


def save_block(db: Session, actor: str, block_id: int | None, name: str,
               steps: list[dict]) -> Block:
    parsed = [Step.model_validate(step) for step in steps]
    if any(step.action == "use" for step in parsed):
        raise ValueError("blok içinde başka blok kullanılamaz")
    existing = db.get(Block, block_id) if block_id is not None else None
    if existing and existing.name != name.strip():
        raise ValueError("blok adı değiştirilemez (senaryolar bu adla çağırır)")
    block = _named(db, Block, block_id, name.strip())
    block.steps = [step.model_dump(exclude_none=True) for step in parsed]
    db.add(block)
    db.flush()
    audit.record(db, actor, "block.saved", block_id=block.id, steps=len(parsed))
    return block


def add_user(db: Session, actor: str, username: str, password: str, role: str) -> User:
    user = security.create_user(db, username, password, role)
    db.flush()
    audit.record(db, actor, "user.created", username=username, role=role)
    return user


def block_steps(db: Session) -> dict[str, list]:
    return {block.name: block.steps for block in db.scalars(select(Block))}

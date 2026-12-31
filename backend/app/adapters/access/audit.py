"""Kim, ne zaman, ne yaptı. Zincir, sonradan yapılan değişikliği ortaya çıkarır."""
import hashlib
import json

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.adapters.persistence.db import AuditEntry, AuditLock, now

_START = "0" * 64


def _digest(entry: AuditEntry) -> str:
    content = [entry.at.isoformat(), entry.actor, entry.action, entry.detail, entry.previous_hash]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def record(db: Session, actor: str, action: str, **detail) -> None:
    record_many(db, actor, action, [detail])


def record_many(db: Session, actor: str, action: str, details: list[dict]) -> None:
    """Aynı işlemin birçok kaydı: kilit ve zincirin son halkası bir kez okunur."""
    if not details:
        return
    # Satır kilidi işlem bitene kadar tutulur; zincir iki kullanıcıda çatallanmaz.
    db.execute(update(AuditLock).where(AuditLock.id == 1).values(writes=AuditLock.writes + 1))
    previous = db.scalar(select(AuditEntry.hash).order_by(AuditEntry.id.desc()).limit(1)) or _START
    for detail in details:
        entry = AuditEntry(at=now(), actor=actor, action=action, detail=detail, previous_hash=previous)
        entry.hash = previous = _digest(entry)
        db.add(entry)
    db.flush()


def verify(db: Session) -> bool:
    """Sondan silmeyi yakalamaz; bunun için kayıtlar dış sisteme (SIEM) de aktarılmalı."""
    previous = _START
    for entry in db.scalars(select(AuditEntry).order_by(AuditEntry.id)):
        if entry.previous_hash != previous or entry.hash != _digest(entry):
            return False
        previous = entry.hash
    return True

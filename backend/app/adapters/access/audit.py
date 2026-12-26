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
    # Satır kilidi işlem bitene kadar tutulur; zincir iki kullanıcıda çatallanmaz.
    db.execute(update(AuditLock).where(AuditLock.id == 1).values(writes=AuditLock.writes + 1))
    last = db.scalar(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(1))
    entry = AuditEntry(at=now(), actor=actor, action=action, detail=detail,
                       previous_hash=last.hash if last else _START)
    entry.hash = _digest(entry)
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

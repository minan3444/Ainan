"""Parola, oturum ve rol kuralları."""
import hashlib
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.db import LoginSession, User, now

ROLES = ("viewer", "runner", "designer", "admin")  # her rol öncekileri kapsar
MIN_PASSWORD = 12
MAX_FAILURES, LOCK_TIME, SESSION_TIME = 5, timedelta(minutes=15), timedelta(hours=8)
_hasher = PasswordHasher()
_dummy_hash = _hasher.hash("kullanici-yok")


def has_role(user: User, minimum: str) -> bool:
    return ROLES.index(user.role) >= ROLES.index(minimum)


def create_user(db: Session, username: str, password: str, role: str) -> User:
    if role not in ROLES:
        raise ValueError(f"rol şunlardan biri olmalı: {', '.join(ROLES)}")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"parola en az {MIN_PASSWORD} karakter olmalı")
    if db.scalar(select(User).where(User.username == username)):
        raise ValueError("bu kullanıcı adı zaten var")
    user = User(username=username, password_hash=_hasher.hash(password), role=role)
    db.add(user)
    return user


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(db: Session, username: str, password: str) -> str | None:
    """Başarılıysa oturum anahtarı döner. Hata nedeni dışarı söylenmez."""
    user = db.scalar(select(User).where(User.username == username))
    locked = bool(user and user.locked_until and user.locked_until > now())
    try:
        _hasher.verify(user.password_hash if user else _dummy_hash, password)
        valid = bool(user) and not locked
    except VerifyMismatchError:
        valid = False
        if user and not locked:
            user.failed_logins += 1
            if user.failed_logins >= MAX_FAILURES:
                user.locked_until, user.failed_logins = now() + LOCK_TIME, 0
    if not valid:
        return None
    user.failed_logins, user.locked_until = 0, None
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=_hash_token(token), user_id=user.id,
                        expires_at=now() + SESSION_TIME))
    return token


def session_user(db: Session, token: str | None) -> User | None:
    session = db.get(LoginSession, _hash_token(token)) if token else None
    return session.user if session and session.expires_at > now() else None


def logout(db: Session, token: str) -> None:
    if session := db.get(LoginSession, _hash_token(token)):
        db.delete(session)

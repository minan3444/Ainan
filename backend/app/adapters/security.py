"""Parola, oturum ve rol kuralları."""
import hashlib
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.adapters import audit
from app.adapters.db import LoginSession, Membership, Project, User, now

ROLES = ("viewer", "runner", "designer", "admin")  # her rol öncekileri kapsar
MIN_PASSWORD = 12
MAX_FAILURES, LOCK_TIME, SESSION_TIME = 5, timedelta(minutes=15), timedelta(hours=8)
_hasher = PasswordHasher()
_dummy_hash = _hasher.hash("kullanici-yok")


def has_role(user: User, minimum: str) -> bool:
    return ROLES.index(user.role) >= ROLES.index(minimum)


def _set_password(user: User, password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"parola en az {MIN_PASSWORD} karakter olmalı")
    user.password_hash = _hasher.hash(password)


def update_user(db: Session, actor: str, user_id: int, role: str, active: bool,
                password: str = "", teams: list[int] | None = None) -> User:
    """Kullanıcı silinmez (denetim izi); devre dışı bırakılır."""
    user = db.get(User, user_id)
    if not user:
        raise LookupError("kullanıcı bulunamadı")
    if role not in ROLES:
        raise ValueError(f"rol şunlardan biri olmalı: {', '.join(ROLES)}")
    if user.username == actor and (role != user.role or not active):
        raise ValueError("kendi rolünüzü veya hesabınızı değiştiremezsiniz")
    teams_changed = teams is not None and set(teams) != set(team_ids(db, user.id))
    changed = (role, active) != (user.role, user.active) or bool(password) or teams_changed
    if teams_changed:
        set_teams(db, user.id, teams)
    user.role, user.active = role, active
    if password:
        _set_password(user, password)
        user.failed_logins, user.locked_until = 0, None
    if changed:  # yetkisi değişenin açık oturumları kapanır
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    audit.record(db, actor, "user.updated", username=user.username, role=role, active=active,
                 password_reset=bool(password), teams=list(team_ids(db, user.id)))
    return user


def change_password(db: Session, user_id: int, old: str, new: str, token: str) -> None:
    user = db.get(User, user_id)
    try:
        _hasher.verify(user.password_hash, old)
    except VerifyMismatchError:
        raise ValueError("mevcut parola hatalı") from None
    _set_password(user, new)
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id,
                                          LoginSession.token_hash != _hash_token(token)))
    audit.record(db, user.username, "user.password_changed")


def team_ids(db: Session, user_id: int) -> tuple[int, ...]:
    return tuple(db.scalars(select(Membership.project_id).where(Membership.user_id == user_id)
                            .order_by(Membership.project_id)))


def set_teams(db: Session, user_id: int, teams: list[int]) -> None:
    if any(not db.get(Project, team) for team in teams):
        raise LookupError("ekip bulunamadı")
    db.execute(delete(Membership).where(Membership.user_id == user_id))
    db.add_all(Membership(user_id=user_id, project_id=team) for team in set(teams))


def create_user(db: Session, username: str, password: str, role: str,
                teams: list[int] | None = None) -> User:
    """teams verilmezse: tek ekip varsa ona eklenir."""
    if role not in ROLES:
        raise ValueError(f"rol şunlardan biri olmalı: {', '.join(ROLES)}")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"parola en az {MIN_PASSWORD} karakter olmalı")
    if db.scalar(select(User).where(User.username == username)):
        raise ValueError("bu kullanıcı adı zaten var")
    user = User(username=username, password_hash=_hasher.hash(password), role=role)
    db.add(user)
    db.flush()
    if teams is None:
        existing = db.scalars(select(Project.id)).all()
        teams = list(existing) if len(existing) == 1 else []
    set_teams(db, user.id, teams)
    return user


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(db: Session, username: str, password: str) -> str | None:
    """Başarılıysa oturum anahtarı döner. Hata nedeni dışarı söylenmez."""
    user = db.scalar(select(User).where(User.username == username))
    locked = bool(user and user.locked_until and user.locked_until > now())
    try:
        _hasher.verify(user.password_hash if user else _dummy_hash, password)
        valid = bool(user) and user.active and not locked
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
    valid = session and session.expires_at > now() and session.user.active
    return session.user if valid else None


def logout(db: Session, token: str) -> None:
    if session := db.get(LoginSession, _hash_token(token)):
        db.delete(session)

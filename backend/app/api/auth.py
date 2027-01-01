"""Giriş, çıkış, oturum ve rol denetimi."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from starlette.concurrency import run_in_threadpool

from app.adapters.access import audit, directory, scope, security
from app.adapters.ops.config import Config
from app.adapters.persistence.db import AppSetting, Project, User
from app.api.throttle import LoginThrottle

COOKIE = "tap_session"
# Parolasını değiştirmesi gereken kullanıcıya yalnız bunlar açıktır.
BEFORE_NEW_PASSWORD = ("/api/me", "/api/password", "/api/logout")


class Credentials(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)
    remember: bool = False


class LoginOptions(BaseModel):
    remember: bool


def remember_allowed(session) -> bool:
    row = session.get(AppSetting, "remember_me")
    return not row or row.value == "1"


def requirer(db: sessionmaker):
    """require("rol"): uç noktaya giriş ve rol şartı ekler."""
    def require(minimum: str):
        def load(token: str | None, path: str):
            with db.begin() as session:
                user = security.session_user(session, token)
                if not user:
                    raise HTTPException(401, "giriş gerekli")
                if user.must_change_password and path not in BEFORE_NEW_PASSWORD:
                    raise HTTPException(403, "önce parolanızı değiştirin")
                if not security.has_role(user, minimum):
                    raise HTTPException(403, "bu işlem için yetkiniz yok")
                teams = security.team_ids(session, user.id)
                session.expunge(user)
                return user, teams

        # async: ekip kapsamı isteğin bağlamında kalsın ve uç noktaya taşınsın.
        async def check(request: Request) -> User:
            user, teams = await run_in_threadpool(load, request.cookies.get(COOKIE), request.url.path)
            selected = request.headers.get("x-project", "")
            scope.use(teams, int(selected) if selected.isdigit() else None, user.role == "admin")
            return user
        return Depends(check)

    return require


def router(db: sessionmaker, require, config: Config) -> APIRouter:
    api = APIRouter()
    throttle = LoginThrottle()

    @api.get("/api/login-options")
    def login_options():  # giriş ekranı için: oturum istemez, gizli bilgi taşımaz
        with db.begin() as session:
            return {"remember": remember_allowed(session)}

    @api.put("/api/login-options")
    def save_login_options(body: LoginOptions, user: User = require("admin")):
        with db.begin() as session:
            session.merge(AppSetting(name="remember_me", value="1" if body.remember else "0"))
            audit.record(session, user.username, "login_options.saved", remember=body.remember)
        return {"ok": True}

    @api.post("/api/login")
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
            persist = bool(token) and body.remember and remember_allowed(session)
        if not token:  # hata, kayıt yazıldıktan sonra fırlatılır
            throttle.failed(body.username, address)
            raise HTTPException(401, "kullanıcı adı veya parola hatalı")
        # "Beni hatırla": çerez tarayıcı kapansa da kalır, ama sunucudaki oturum süresini aşmaz.
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                            max_age=int(security.SESSION_TIME.total_seconds()) if persist else None,
                            secure=request.url.scheme == "https")
        return {"ok": True}

    @api.post("/api/logout")
    def logout(request: Request, response: Response, user: User = require("viewer")):
        with db.begin() as session:
            security.logout(session, request.cookies[COOKIE])
            audit.record(session, user.username, "logout")
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @api.get("/api/me")
    def me(user: User = require("viewer")):
        with db.begin() as session:
            mine = security.team_ids(session, user.id)
            query = select(Project).order_by(Project.name)
            if user.role != "admin":
                query = query.where(Project.id.in_(mine))
            teams = [{"id": p.id, "name": p.name} for p in session.scalars(query)]
        return {"username": user.username, "role": user.role, "teams": teams,
                "features": sorted(config.features),
                "must_change_password": user.must_change_password}

    return api

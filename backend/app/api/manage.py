"""Ortam, kullanıcı, parola ve adım bloğu uç noktaları."""
from collections.abc import Callable

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters.access import security
from app.adapters.persistence import library
from app.adapters.persistence.db import Block, DataTable, Environment, Project, User


class EnvironmentBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    variables: dict[str, str] = Field(max_length=50)


class TeamBody(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class UserBody(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[\w.\-@]+$")
    password: str = Field(max_length=200)
    role: str
    team_ids: list[int] | None = Field(default=None, max_length=200)


class UserUpdate(BaseModel):
    role: str
    active: bool
    password: str = Field(default="", max_length=200)
    team_ids: list[int] | None = Field(default=None, max_length=200)


class PasswordBody(BaseModel):
    old: str = Field(max_length=200)
    new: str = Field(max_length=200)


class BlockBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    steps: list[dict] = Field(min_length=1, max_length=200)


class TableBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    rows: list[dict[str, str]] = Field(min_length=1, max_length=200)


def router(db: sessionmaker, require: Callable, cookie: str, config) -> APIRouter:
    routes = APIRouter(prefix="/api")

    def write(action, *args):
        """İşlemi tek transaction'da yapar; kural ihlali 422 döner."""
        try:
            with db.begin() as session:
                result = action(session, *args)
                return {"id": getattr(result, "id", None)}
        except ValidationError as exc:
            raise HTTPException(422, "; ".join(e["msg"] for e in exc.errors())) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @routes.get("/environments")
    def environments(user: User = require("viewer")):
        with db.begin() as session:
            return [{"id": e.id, "name": e.name, "variables": e.variables}
                    for e in session.scalars(select(Environment).order_by(Environment.id))]

    @routes.post("/environments", status_code=201)
    def create_environment(body: EnvironmentBody, user: User = require("admin")):
        return write(library.save_environment, user.username, None, body.name, body.variables)

    @routes.put("/environments/{environment_id}")
    def update_environment(environment_id: int, body: EnvironmentBody,
                           user: User = require("admin")):
        return write(library.save_environment, user.username, environment_id, body.name,
                     body.variables)

    @routes.delete("/environments/{environment_id}")
    def delete_environment(environment_id: int, user: User = require("admin")):
        return write(library.delete_environment, user.username, environment_id)

    @routes.get("/teams")
    def teams(user: User = require("admin")):
        with db.begin() as session:
            return [{"id": p.id, "name": p.name}
                    for p in session.scalars(select(Project).order_by(Project.name))]

    @routes.post("/teams", status_code=201)
    def create_team(body: TeamBody, user: User = require("admin")):
        return write(library.save_team, user.username, body.name)

    @routes.put("/teams/{team_id}")
    def rename_team(team_id: int, body: TeamBody, user: User = require("admin")):
        ldap = config.current_ldap()
        with db.begin() as session:
            team = session.get(Project, team_id)
            old = team.name if team else None
        # LDAP ekibi ada göre bulur: eşleme eski adı gösterirken değiştirmek üyeleri ekipsiz bırakır.
        if ldap and old != body.name.strip() and old in ldap.group_teams.values():
            raise HTTPException(422, f'"{old}" LDAP grup eşlemesinde kullanılıyor; önce eşlemedeki ekip adını '
                                     "yeni adla değiştirin, hemen ardından burada değiştirin")
        return write(library.save_team, user.username, body.name, team_id)

    @routes.get("/blocks")
    def blocks(user: User = require("viewer")):
        with db.begin() as session:
            return [{"id": b.id, "team_id": b.project_id, "name": b.name, "steps": b.steps}
                    for b in session.scalars(select(Block).order_by(Block.name))]

    @routes.post("/blocks", status_code=201)
    def create_block(body: BlockBody, user: User = require("designer")):
        return write(library.save_block, user.username, None, body.name, body.steps)

    @routes.put("/blocks/{block_id}")
    def update_block(block_id: int, body: BlockBody, user: User = require("designer")):
        return write(library.save_block, user.username, block_id, body.name, body.steps)

    @routes.get("/data-tables")
    def data_tables(user: User = require("viewer")):
        with db.begin() as session:
            return [{"id": t.id, "team_id": t.project_id, "name": t.name, "rows": t.rows}
                    for t in session.scalars(select(DataTable).order_by(DataTable.name))]

    @routes.post("/data-tables", status_code=201)
    def create_table(body: TableBody, user: User = require("designer")):
        return write(library.save_table, user.username, None, body.name, body.rows)

    @routes.put("/data-tables/{table_id}")
    def update_table(table_id: int, body: TableBody, user: User = require("designer")):
        return write(library.save_table, user.username, table_id, body.name, body.rows)

    @routes.delete("/data-tables/{table_id}")
    def delete_table(table_id: int, user: User = require("runner")):
        return write(library.delete_table, user.username, table_id)

    @routes.get("/users")
    def users(user: User = require("admin")):
        with db.begin() as session:
            return [{"id": u.id, "username": u.username, "role": u.role, "active": u.active,
                     "source": u.source,
                     "team_ids": list(security.team_ids(session, u.id))}
                    for u in session.scalars(select(User).order_by(User.username))]

    @routes.post("/users", status_code=201)
    def create_user(body: UserBody, user: User = require("admin")):
        return write(library.add_user, user.username, body.username, body.password, body.role,
                     body.team_ids)

    @routes.put("/users/{user_id}")
    def update_user(user_id: int, body: UserUpdate, user: User = require("admin")):
        return write(security.update_user, user.username, user_id, body.role, body.active,
                     body.password, body.team_ids)

    @routes.post("/password")
    def change_password(body: PasswordBody, request: Request, user: User = require("viewer")):
        return write(security.change_password, user.id, body.old, body.new,
                     request.cookies[cookie])

    return routes

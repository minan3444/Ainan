"""Veritabanı bağlantıları: tanımlama yalnız yönetici; test yazan yalnız adları görür."""
from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import sessionmaker

from app.adapters.access import scope
from app.adapters.access.vault import Vault
from app.adapters.persistence import datasources
from app.adapters.persistence.db import User


class AccountBody(BaseModel):
    name: str = Field(max_length=60)
    username: str = Field(max_length=100)
    password: str = Field(default="", max_length=500)  # boş: değişmez


class ConnectionBody(BaseModel):
    name: str = Field(max_length=60)
    kind: str = Field(max_length=16)
    host: str = Field(max_length=200)
    port: int | None = Field(default=None, ge=1, le=65535)
    database: str = Field(max_length=128)
    account_id: int | None = None
    verify: bool = True
    teams: list[int] | None = Field(default=None, max_length=1000)  # boş (null): tüm ekipler


def router(db: sessionmaker, require: Callable, vault: Vault) -> APIRouter:
    routes = APIRouter(prefix="/api/data-sources")

    def attempt(task: Callable):
        try:
            with db.begin() as session:
                return {"id": task(session)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @routes.get("")
    def overview(user: User = require("admin")):
        with db.begin() as session:
            return datasources.overview(session)

    @routes.get("/names")
    def names(user: User = require("designer")):
        with db.begin() as session:
            return datasources.names_for(session, scope.visible.get())

    @routes.post("/accounts", status_code=201)
    def add_account(body: AccountBody, user: User = require("admin")):
        return attempt(lambda s: datasources.save_account(s, vault, user.username, None, **body.model_dump()))

    @routes.put("/accounts/{key}")
    def change_account(key: int, body: AccountBody, user: User = require("admin")):
        return attempt(lambda s: datasources.save_account(s, vault, user.username, key, **body.model_dump()))

    @routes.delete("/accounts/{key}")
    def delete_account(key: int, user: User = require("admin")):
        return attempt(lambda s: datasources.delete_account(s, user.username, key))

    @routes.post("/connections", status_code=201)
    def add_connection(body: ConnectionBody, user: User = require("admin")):
        return attempt(lambda s: datasources.save_connection(s, user.username, None, **body.model_dump()))

    @routes.put("/connections/{key}")
    def change_connection(key: int, body: ConnectionBody, user: User = require("admin")):
        return attempt(lambda s: datasources.save_connection(s, user.username, key, **body.model_dump()))

    @routes.delete("/connections/{key}")
    def delete_connection(key: int, user: User = require("admin")):
        return attempt(lambda s: datasources.delete_connection(s, user.username, key))

    @routes.post("/connections/{key}/test")
    def test_connection(key: int, user: User = require("admin")):
        try:
            datasources.check(db, vault, key)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    return routes

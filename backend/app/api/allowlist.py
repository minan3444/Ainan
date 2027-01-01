"""İzinli sunucu listesi (yalnız yönetici)."""
from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters.access import allowlist
from app.adapters.persistence.db import AllowedHost, User
from app.adapters.ops.config import Config


class Addresses(BaseModel):
    kind: str = Field(max_length=16)
    text: str = Field(max_length=20_000)


class Address(BaseModel):
    kind: str = Field(max_length=16)
    host: str = Field(max_length=2_000)
    note: str = Field(default="", max_length=200)


def router(db: sessionmaker, require: Callable, config: Config) -> APIRouter:
    routes = APIRouter(prefix="/api/allowlist")
    base_hosts = getattr(config.policy, "base_hosts", config.policy.hosts)

    def editable() -> None:
        if not config.allowlist_editable:
            raise HTTPException(403, "liste bu kurulumda yalnız config/tap.yaml dosyasından değiştirilir")

    @routes.get("")
    def listing(user: User = require("admin")):
        files = [("test", h) for h in sorted(base_hosts)] + [("integration", h) for h in config.integration_hosts]
        items = [{"id": None, "kind": kind, "host": host, "note": "", "added_by": "", "created_at": ""}
                 for kind, host in files]
        if config.allowlist_editable:
            with db.begin() as session:
                items += [{"id": r.id, "kind": r.kind, "host": r.host, "note": r.note or "",
                           "added_by": r.added_by, "created_at": r.created_at.isoformat() + "Z"}
                          for r in session.scalars(select(AllowedHost).order_by(AllowedHost.host))]
        return {"editable": config.allowlist_editable, "items": items}

    @routes.post("", status_code=201)
    def add(body: Addresses, user: User = require("admin")):
        editable()
        try:
            with db.begin() as session:
                return {"added": allowlist.add(session, user.username, body.kind, body.text)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @routes.put("/{key}")
    def change(key: int, body: Address, user: User = require("admin")):
        editable()
        try:
            with db.begin() as session:
                allowlist.update(session, user.username, key, body.kind, body.host, body.note)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    @routes.delete("/{key}")
    def remove(key: int, user: User = require("admin")):
        editable()
        with db.begin() as session:
            allowlist.remove(session, user.username, key)
        return {"ok": True}

    return routes

"""Entegrasyon uç noktaları (yalnız yönetici)."""
import os
from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import sessionmaker

from app.adapters.connectors import integrations
from app.adapters.persistence.db import User
from app.adapters.ops.config import Config
from app.adapters.access.vault import Vault


class IntegrationBody(BaseModel):
    url: str = Field(default="", max_length=300)
    project: str = Field(default="", max_length=32)
    secret: str = Field(default="", max_length=1000)
    options: dict[str, str] = Field(default={}, max_length=20)


def router(db: sessionmaker, require: Callable, config: Config, vault: Vault) -> APIRouter:
    routes = APIRouter(prefix="/api/integrations")

    def known(name: str) -> str:
        if name not in integrations.NAMES:
            raise HTTPException(404, "bilinmeyen entegrasyon")
        return name

    def attempt(task: Callable):
        try:
            with db.begin() as session:
                task(session)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    @routes.get("")
    def overview(user: User = require("admin")):
        notify = config.notify
        with db.begin() as session:
            saved = integrations.status(session)
        return {**saved, "hosts": list(config.hosts_for_integrations()),
                "ldap_file": bool(config.ldap), "smtp_file": bool(notify and notify.host),
                "webhook_file": bool(notify and notify.webhook and os.environ.get("TAP_NOTIFY_WEBHOOK"))}

    @routes.put("/{name}")
    def save(name: str, body: IntegrationBody, user: User = require("admin")):
        known(name)
        return attempt(lambda s: integrations.save(s, vault, config.hosts_for_integrations(), user.username,
                                                   name, **body.model_dump()))

    @routes.delete("/{name}")
    def delete(name: str, user: User = require("admin")):
        known(name)
        return attempt(lambda s: integrations.delete(s, user.username, name))

    @routes.post("/{name}/test")
    def test(name: str, user: User = require("admin")):
        known(name)
        return attempt(lambda s: integrations.check(s, vault, config.hosts_for_integrations(), name))

    return routes

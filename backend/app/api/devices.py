"""Cihaz yönetimi uç noktaları (yalnız yönetici)."""
from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters.persistence import inventory
from app.adapters.persistence.db import Device, User
from app.adapters.ops.config import Config
from app.adapters.ops.logs import redact
from app.adapters.running.runners.mobile import DriverError


class DeviceBody(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[\w .\-]+$")
    platform: Literal["android", "ios"]
    server: str = Field(min_length=1, max_length=300)
    udid: str = Field(default="", max_length=200)
    app: str = Field(default="", max_length=200)       # paket adı / bundle id
    activity: str = Field(default="", max_length=200)  # yalnız Android
    screenshots: bool = False
    active: bool = True


def router(db: sessionmaker, require: Callable, config: Config) -> APIRouter:
    routes = APIRouter(prefix="/api/devices")

    def write(action, *args):
        try:
            with db.begin() as session:
                return action(session, *args)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    def save(user: User, device_id: int | None, body: DeviceBody):
        def run(session):
            fields = {"udid": body.udid, "app": body.app, "activity": body.activity}
            return {"id": inventory.save(session, user.username, config, device_id, body.name, body.platform,
                                         body.server, fields, body.screenshots, body.active).id}
        return write(run)

    @routes.get("")
    def listing(user: User = require("admin")):
        everything = inventory.effective(db, config).devices
        state = inventory.states(everything)
        with db.begin() as session:
            rows = list(session.scalars(select(Device).order_by(Device.name)))
            added = [{"id": r.id, "name": r.name, "platform": r.platform, "server": r.server,
                      "screenshots": r.screenshots, "active": r.active,
                      **inventory.fields_of(r.platform, r.capabilities),
                      "state": state.get(r.name, "disabled") if r.active else "disabled"} for r in rows]
        fixed = [{"id": None, "name": d.name, "platform": d.platform, "server": d.server,
                  "active": True, "state": state[d.name]} for d in config.devices]
        return fixed + added

    @routes.post("", status_code=201)
    def create(body: DeviceBody, user: User = require("admin")):
        return save(user, None, body)

    @routes.put("/{device_id}")
    def update(device_id: int, body: DeviceBody, user: User = require("admin")):
        return save(user, device_id, body)

    @routes.delete("/{device_id}")
    def remove(device_id: int, user: User = require("admin")):
        write(inventory.delete, user.username, device_id)
        return {"ok": True}

    @routes.post("/{name}/test")
    def test(name: str, user: User = require("admin")):
        device = next((d for d in inventory.effective(db, config).devices if d.name == name), None)
        if not device:
            raise LookupError("cihaz bulunamadı veya kapalı")
        try:
            inventory.connection_test(config, device)
        except DriverError as exc:
            raise HTTPException(422, redact(str(exc).splitlines()[0])) from None
        except LookupError:
            raise HTTPException(409, "cihaz şu an kullanımda") from None
        return {"ok": True}

    return routes

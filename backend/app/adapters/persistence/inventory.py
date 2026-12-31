"""Uygulamadan yönetilen cihazlar: kayıt, durum ve ayar dosyasındakilerle birleştirme.

Cihazı yalnız yönetici ekler; test yazan sunucu adresi veya cihaz tanımlayamaz.
"""
import dataclasses
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.access import audit
from app.adapters.running import devices
from app.adapters.persistence.db import Device as Row
from app.adapters.ops.config import Config
from app.adapters.running.runners.mobile import DriverError, MobileRunner

CAPABILITIES = {"android": {"udid": "appium:udid", "app": "appium:appPackage", "activity": "appium:appActivity"},
                "ios": {"udid": "appium:udid", "app": "appium:bundleId"}}


def capabilities(platform: str, fields: dict) -> dict:
    return {key: fields[name].strip() for name, key in CAPABILITIES.get(platform, {}).items()
            if fields.get(name, "").strip()}


def fields_of(platform: str, caps: dict) -> dict:
    return {name: caps.get(key, "") for name, key in CAPABILITIES[platform].items()}


def _device(row: Row) -> devices.Device:
    return devices.Device(row.name, row.platform, row.server, dict(row.capabilities), row.screenshots)


def effective(db: sessionmaker, config: Config) -> Config:
    """Ayar dosyasındaki cihazlar + uygulamadan eklenen etkin cihazlar."""
    taken = {d.name for d in config.devices}
    with db.begin() as session:
        added = tuple(_device(r) for r in session.scalars(select(Row).where(Row.active).order_by(Row.name))
                      if r.name not in taken)
    return dataclasses.replace(config, devices=config.devices + added)


def save(session: Session, actor: str, config: Config, device_id: int | None, name: str,
         platform: str, server: str, fields: dict, screenshots: bool, active: bool) -> Row:
    name = name.strip()
    if not name:
        raise ValueError("cihaz adı gerekli")
    caps = capabilities(platform, fields)
    # Ayar dosyasıyla aynı denetim: platform ve https kuralı.
    checked, = devices.parse({name: {"platform": platform, "server": server.strip(),
                                     "capabilities": caps, "screenshots": screenshots}})
    other = session.scalar(select(Row).where(Row.name == name))
    if name in {d.name for d in config.devices} or (other and other.id != device_id):
        raise ValueError("bu adda bir cihaz zaten var")
    row = session.get(Row, device_id) if device_id else Row()
    if not row:
        raise LookupError("cihaz bulunamadı")
    row.name, row.platform, row.server = checked.name, checked.platform, checked.server
    row.capabilities, row.screenshots, row.active = caps, screenshots, active
    session.add(row)
    session.flush()
    audit.record(session, actor, "device.changed" if device_id else "device.added",
                 name=row.name, server=row.server, active=active)
    return row


def delete(session: Session, actor: str, device_id: int) -> None:
    row = session.get(Row, device_id)
    if not row:
        raise LookupError("cihaz bulunamadı")
    audit.record(session, actor, "device.removed", name=row.name)
    session.delete(row)


def _state(device: devices.Device) -> str:
    if devices.is_busy(device.name):
        return "busy"
    try:
        reply = httpx.get(f"{device.server}/status", timeout=2, trust_env=False)
    except httpx.HTTPError:
        return "offline"
    return "ready" if reply.status_code == 200 else "offline"


def states(items: tuple[devices.Device, ...]) -> dict[str, str]:
    """busy | ready (Appium yanıt veriyor) | offline."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip((d.name for d in items), pool.map(_state, items)))


def connection_test(config: Config, device: devices.Device) -> None:
    """Cihazda gerçekten oturum açıp kapatır; hata varsa yükselir."""
    with devices.lease((device,), device.platform, wait=0), tempfile.TemporaryDirectory() as folder:
        try:
            with MobileRunner(config, Path(folder), device):
                pass
        except httpx.HTTPError:
            raise DriverError("Appium sunucusuna ulaşılamadı") from None

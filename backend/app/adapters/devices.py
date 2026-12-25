"""Cihaz havuzu: bu makineye bağlı gerçek veya sanal mobil cihazlar.

Cihazlar yalnız koşan makinenin config/tap.yaml dosyasında tanımlanır; test dosyası sunucu adresi
veya cihaz seçemez. Bir cihazda aynı anda tek test koşar.
"""
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from urllib.parse import urlsplit

PLATFORMS = ("android", "ios")
WAIT_SECONDS = 300

_busy: set[str] = set()
_changed = threading.Condition()


@dataclass(frozen=True)
class Device:
    name: str
    platform: str
    server: str                                   # Appium adresi
    capabilities: dict = field(default_factory=dict)
    screenshots: bool = False                     # mobil görüntüde girilen değerler maskelenemez


def parse(data: dict) -> tuple[Device, ...]:
    found = []
    for name, item in (data or {}).items():
        item = item or {}
        platform, server = str(item.get("platform", "")).lower(), str(item.get("server", ""))
        url = urlsplit(server)
        local = url.hostname in ("127.0.0.1", "localhost", "::1")
        if platform not in PLATFORMS:
            raise ValueError(f"cihaz {name}: platform android veya ios olmalı")
        if url.scheme != "https" and not (url.scheme == "http" and local):
            raise ValueError(f"cihaz {name}: server https olmalı (yalnız bu makinedeyse http)")
        found.append(Device(str(name), platform, server.rstrip("/"),
                            dict(item.get("capabilities") or {}), bool(item.get("screenshots", False))))
    return tuple(found)


def is_busy(name: str) -> bool:
    with _changed:
        return name in _busy


def free_platforms(devices: tuple[Device, ...]) -> list[str]:
    """Şu an iş alınabilecek platformlar; web her zaman vardır."""
    with _changed:
        free = {d.platform for d in devices if d.name not in _busy}
    return ["web", *sorted(free)]


@contextmanager
def lease(devices: tuple[Device, ...], platform: str, wait: float = WAIT_SECONDS):
    """Boş bir cihazı ayırır; hepsi doluysa bekler."""
    matching = [d for d in devices if d.platform == platform]
    if not matching:
        raise LookupError(f"bu makinede {platform} cihazı tanımlı değil (config/tap.yaml devices)")
    deadline = time.monotonic() + wait
    with _changed:
        while not (free := [d for d in matching if d.name not in _busy]):
            if not _changed.wait(max(0, deadline - time.monotonic())) and time.monotonic() >= deadline:
                raise LookupError(f"boş {platform} cihazı bulunamadı")
        device = free[0]
        _busy.add(device.name)
    try:
        yield device
    finally:
        with _changed:
            _busy.discard(device.name)
            _changed.notify_all()

"""Süren kayıtların bellekteki durumu: web işleri, mobil oturumlar ve boşta kalanın kapatılması."""
import dataclasses
import threading
import time
import uuid

import httpx
from yaml import YAMLError

from app.adapters.ops.files import load_yaml
from app.adapters.ops.logs import log
from app.adapters.running.mobile_recorder import MobileRecording
from app.adapters.running.recorder import to_yaml
from app.adapters.running.runners.mobile import DriverError

IDLE_SECONDS = 300          # mobil kayıtta işlem yoksa cihaz bırakılır
KEEP_SECONDS = 3600         # web kaydı sonucu bu süre tutulur


@dataclasses.dataclass
class WebJob:
    owner: int
    url: str
    base_url: str
    target: str
    status: str = "waiting"   # waiting | recording | done | failed
    source: str = ""
    error: str = ""
    created: float = dataclasses.field(default_factory=time.monotonic)


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.web: dict[str, WebJob] = {}
        self.mobile: dict[str, tuple[int, MobileRecording, threading.Timer]] = {}

    def add_web(self, job: WebJob) -> str:
        with self.lock:
            now = time.monotonic()
            self.web = {k: v for k, v in self.web.items() if now - v.created < KEEP_SECONDS}
            if any(j.status in ("waiting", "recording") and (j.owner == job.owner or j.target == job.target)
                   for j in self.web.values()):
                raise ValueError("süren bir kayıt var; önce onu bitirin veya iptal edin")
            key = uuid.uuid4().hex
            self.web[key] = job
            return key

    def next_for_agent(self, name: str) -> tuple[str, WebJob] | None:
        with self.lock:
            for key, job in self.web.items():
                if job.target == name and job.status == "waiting":
                    job.status = "recording"
                    return key, job
        return None

    def finish_web(self, key: str, source: str | None, error: str | None):
        job = self.web.get(key)
        if not job or job.status != "recording":
            return
        if source:
            # Ortam adresiyle başlayan adımlar {{base_url}} olur: senaryo her ortamda koşar.
            try:
                case = load_yaml(source)
                for step in case.get("steps", []):
                    if job.base_url and str(step.get("url", "")).startswith(job.base_url):
                        step["url"] = "{{base_url}}" + step["url"][len(job.base_url):]
                job.source, job.status = to_yaml(case), "done"
            except (ValueError, YAMLError, AttributeError):
                job.error, job.status = "kayıt okunamadı", "failed"
        else:
            job.error, job.status = error or "kayıt yapılamadı", "failed"

    def drop_mobile(self, key: str):
        with self.lock:
            entry = self.mobile.pop(key, None)
        if entry:
            entry[2].cancel()
            try:
                entry[1].close()
            except (DriverError, httpx.HTTPError):
                log.warning("mobile_session_not_closed", extra={"data": {"recording": key}})

    def keep_alive(self, key: str, owner: int, session: MobileRecording):
        timer = threading.Timer(IDLE_SECONDS, self.drop_mobile, args=(key,))
        timer.daemon = True
        with self.lock:
            old = self.mobile.get(key)
            if old:
                old[2].cancel()
            self.mobile[key] = (owner, session, timer)
        timer.start()

    def close(self):
        for key in list(self.mobile):
            self.drop_mobile(key)

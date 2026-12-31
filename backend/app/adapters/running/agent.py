"""Uzak koşum ajanı (`tap agent`): merkezden HTTPS ile iş ister, sonucu geri yollar.

Ajan hiçbir port açmaz ve veritabanına bağlanmaz. İzinli adresler ve gizli değerler ajanın
kendi ayarından gelir; merkez bunları göndermez.
"""
import base64
import logging
import shutil
import ssl
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.adapters.running import browsers, devices
from app.adapters.running.execution import execute
from app.adapters.ops.logs import redact
from app.adapters.running.recorder import record
from app.adapters.ops.config import Config

log = logging.getLogger("tap")
IDLE_SECONDS = 3
HEARTBEAT_SECONDS = 30


def client(server: str, token: str, ca_file: str | None = None) -> httpx.Client:
    url = urlsplit(server)
    local = url.hostname in ("127.0.0.1", "localhost", "::1")
    if url.scheme != "https" and not (url.scheme == "http" and local):
        raise ValueError("merkez adresi https olmalı (anahtar açık gönderilmez)")
    context = ssl.create_default_context(cafile=ca_file)  # işletim sistemi sertifika deposu
    return httpx.Client(base_url=server.rstrip("/"), verify=context, timeout=30,
                        headers={"Authorization": f"Bearer {token}", "X-Requested-With": "tap"})


def record_for(api: httpx.Client, config: Config, work_dir: Path, wanted: dict) -> None:
    """Uygulamadan istenen kaydı bu bilgisayarda açar; adres bu makinenin izin listesinden geçer."""
    print(f"Kayıt istendi: {wanted['url'].split('?')[0]} — açılan tarayıcıyı bitince kapatın.")
    try:
        body = {"source": record(config, wanted["url"], "Kaydedilen senaryo", work_dir / "record")}
    except Exception as exc:
        log.exception("record_error")
        body = {"error": redact((str(exc).splitlines() or [type(exc).__name__])[0])[:500]}
    api.post(f"/api/agent/recordings/{wanted['id']}", json=body).raise_for_status()


def run_next(api: httpx.Client, config: Config, work_dir: Path, recording: bool = False) -> bool:
    """Bir iş alıp koşar. İş yoksa False."""
    offer = {"platforms": devices.free_platforms(config.devices), "record": recording,
             "browsers": browsers.installed()}
    reply = api.post("/api/agent/poll", json=offer).raise_for_status().json()
    if reply.get("record"):
        record_for(api, config, work_dir, reply["record"])
    job = reply["job"]
    if not job:
        return False
    base, folder = f"/api/agent/jobs/{job['id']}", work_dir / job["id"]

    def send_step(result):
        image = None
        if result.screenshot and Path(result.screenshot).is_file():
            image = base64.b64encode(Path(result.screenshot).read_bytes()).decode()
        body = {**result.model_dump(exclude={"screenshot"}), "image": image}
        return api.post(f"{base}/steps", json=body).raise_for_status().json().get("cancel")

    def query(number, step):
        body = {"number": number, "source": step.source, "value": step.value}
        reply = api.post(f"{base}/query", json=body, timeout=60)  # bağlanma + sorgu süresinden uzun
        if reply.status_code == 422:
            raise ValueError(reply.json()["detail"])
        return reply.raise_for_status().json()["value"]

    done = threading.Event()

    def heartbeat():
        while not done.wait(HEARTBEAT_SECONDS):
            try:
                api.post(f"{base}/heartbeat")
            except httpx.HTTPError:
                pass  # merkez geçici olarak yoksa koşum sürer

    beat = threading.Thread(target=heartbeat, daemon=True)
    beat.start()
    try:
        status, error, learned, tries = execute(job, config, folder, send_step, query)
        api.post(f"{base}/finish", json={"status": status, "error": error,
                                         "learned": learned, "tries": tries}).raise_for_status()
        log.info("agent_job_finished", extra={"data": {"job": job["id"], "status": status}})
    finally:
        done.set()
        beat.join()
        shutil.rmtree(folder, ignore_errors=True)  # görüntüler ajanda kalmaz
    return True


def work(server: str, token: str, config: Config, stop: threading.Event,
         slots: int = 1, ca_file: str | None = None, recording: bool = False) -> None:
    """slots: aynı anda koşulacak tarayıcı sayısı."""
    def loop(work_dir: Path):
        with client(server, token, ca_file) as api:
            while not stop.is_set():
                try:
                    busy = run_next(api, config, work_dir, recording)
                except (httpx.HTTPError, ValueError) as exc:
                    log.warning("agent_server_error", extra={"data": {"type": type(exc).__name__}})
                    busy = False
                if not busy:
                    stop.wait(IDLE_SECONDS)

    client(server, token, ca_file).close()  # adres ve sertifika hatası hemen görünsün
    with tempfile.TemporaryDirectory(prefix="tap-agent-") as folder:
        threads = [threading.Thread(target=loop, args=(Path(folder),)) for _ in range(slots)]
        for thread in threads:
            thread.start()
        try:
            for thread in threads:
                while thread.is_alive():
                    thread.join(1)  # aralıklı bekleme: Ctrl+C yakalanabilsin
        finally:
            stop.set()
            for thread in threads:
                thread.join()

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

from app.adapters import devices
from app.adapters.execution import execute
from app.adapters.files import Config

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


def run_next(api: httpx.Client, config: Config, work_dir: Path) -> bool:
    """Bir iş alıp koşar. İş yoksa False."""
    offer = {"platforms": devices.free_platforms(config.devices)}
    job = api.post("/api/agent/poll", json=offer).raise_for_status().json()["job"]
    if not job:
        return False
    base, folder = f"/api/agent/jobs/{job['id']}", work_dir / job["id"]

    def send_step(result):
        image = None
        if result.screenshot and Path(result.screenshot).is_file():
            image = base64.b64encode(Path(result.screenshot).read_bytes()).decode()
        body = {**result.model_dump(exclude={"screenshot"}), "image": image}
        api.post(f"{base}/steps", json=body).raise_for_status()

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
        status, error, learned, tries = execute(job, config, folder, send_step)
        api.post(f"{base}/finish", json={"status": status, "error": error,
                                         "learned": learned, "tries": tries}).raise_for_status()
        log.info("agent_job_finished", extra={"data": {"job": job["id"], "status": status}})
    finally:
        done.set()
        beat.join()
        shutil.rmtree(folder, ignore_errors=True)  # görüntüler ajanda kalmaz
    return True


def work(server: str, token: str, config: Config, stop: threading.Event,
         slots: int = 1, ca_file: str | None = None) -> None:
    """slots: aynı anda koşulacak tarayıcı sayısı."""
    def loop(work_dir: Path):
        with client(server, token, ca_file) as api:
            while not stop.is_set():
                try:
                    busy = run_next(api, config, work_dir)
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

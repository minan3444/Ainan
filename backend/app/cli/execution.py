"""Koşum komutları: tek dosya, plan (yerel veya merkezde) ve kayıt."""
import getpass
import os
import sys
import time
import uuid
from pathlib import Path

import httpx
import yaml
from playwright.sync_api import Error
from sqlalchemy import select

from app.adapters.access.vault import Vault
from app.adapters.connectors import integrations, plugins
from app.adapters.ops import report
from app.adapters.ops.files import load_test
from app.adapters.ops.logs import log, redact, register_secret, run_id
from app.adapters.persistence import planning
from app.adapters.persistence.db import Plan, Run, connect
from app.adapters.running import agent as agent_client
from app.adapters.running.execution import open_runner
from app.adapters.running.recorder import record
from app.adapters.running.worker import run_one
from app.application.run_test import run_test
from app.cli import admin, common


def run_file(path: Path) -> int:
    try:
        run_id.set(uuid.uuid4().hex)
        config = common.load_config()
        test = load_test(path, config.variables)
        print(f"Test: {test.name}")
        log.info("run_started", extra={"data": {"test": test.name}})
        passed, blocked = True, []
        for row in range(max(1, len(test.data))):
            if test.data:
                print(f"Veri satırı {row + 1}/{len(test.data)}")
            artifacts = common.ROOT / "artifacts" / run_id.get() / str(row + 1)
            with open_runner(config, test.platform, artifacts) as runner:
                passed &= run_test(load_test(path, config.variables, row), runner, common.show)
            blocked += runner.blocked
        log.info("run_finished", extra={"data": {"test": test.name, "passed": passed}})
    except (OSError, ValueError, yaml.YAMLError, Error) as exc:
        # pydantic'in ValidationError'ı ValueError'dur; girilen değerleri yazdırma.
        errors = getattr(exc, "errors", None)
        message = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in errors()) \
            if callable(errors) else str(exc).splitlines()[0]
        log.error("run_error", extra={"data": {"type": type(exc).__name__, "message": message}})
        print(f"HATA: {message}", file=sys.stderr)
        return 2
    for url in dict.fromkeys(blocked):
        print(f"  UYARI engellenen istek: {url}")
    print("SONUÇ: GEÇTİ" if passed else "SONUÇ: KALDI")
    return 0 if passed else 1


NO_WORKER_SECONDS = 120


def run_plan(name: str, junit: Path | None) -> int:
    admin.init()
    db, config = connect(common.database_url()), common.load_config()
    db.configure(info={"four_eyes": config.four_eyes})
    registry = plugins.load(common.ROOT / "plugins", config.plugins)
    vault = Vault(common.ROOT / "data" / "master.key")
    config = integrations.connect_events(db, config, vault, registry)
    with db.begin() as session:
        found = session.scalars(select(Plan).where(Plan.name == name)).all()
        if len(found) > 1:
            print(f"HATA: {name} adlı plan birden çok ekipte var; --server ve ekip anahtarıyla çalıştırın",
                  file=sys.stderr)
            return 2
        plan = found[0] if found else None
        if not plan:
            print(f"HATA: plan bulunamadı: {name}", file=sys.stderr)
            return 2
        queued = planning.run_plan(session, f"cli:{getpass.getuser()}", plan.id)
        batch, not_run = queued.id, list(queued.skipped or [])
    idle_since = time.monotonic()
    while True:
        while run_one(db, config, common.ROOT / "artifacts", registry, vault):
            idle_since = time.monotonic()
        with db.begin() as session:  # başka bir worker'ın aldığı işleri bekle
            statuses = session.scalars(select(Run.status).where(Run.batch_id == batch)).all()
        if not {"queued", "running", "cancelling"} & set(statuses):
            break
        if {"running", "cancelling"} & set(statuses):
            idle_since = time.monotonic()
        elif time.monotonic() - idle_since > NO_WORKER_SECONDS:
            print("HATA: sıradaki koşumları alacak makine yok (mobil cihaz, hedef makine veya seçilen tarayıcı)",
                  file=sys.stderr)
            return 1
        time.sleep(1)
    if junit:
        with db.begin() as session:
            junit.write_text(report.junit(session, batch), encoding="utf-8")
    print(f"{statuses.count('passed')}/{len(statuses)} koşum geçti")
    if not_run:
        print(f"BAŞARISIZ: onaysız olduğu için koşulmadı: {', '.join(not_run)}")
    with db.begin() as session:
        runs = list(session.scalars(select(Run).where(Run.batch_id == batch)))
        if flaky := sum(r.quarantined and r.status != "passed" for r in runs):
            print(f"UYARI: karantinadaki {flaky} koşum kaldı; kapıyı düşürmedi")
        return 0 if report.passes(runs, not_run) else 1


def remote_plan(name: str, server: str, junit: Path | None, timeout_minutes: int,
                ca_file: str | None) -> int:
    """Pipeline kapısı: 0 yalnız her senaryo geçtiyse."""
    token = os.environ.get("TAP_PIPELINE_TOKEN", "")
    if not token:
        print("HATA: TAP_PIPELINE_TOKEN tanımlı değil", file=sys.stderr)
        return 2
    register_secret(token)
    deadline = time.monotonic() + timeout_minutes * 60
    with agent_client.client(server, token, ca_file) as api:
        reply = api.post("/api/pipeline/runs", json={"plan": name})
        if reply.status_code >= 400:
            print(f"HATA: {reply.status_code} {reply.json().get('detail', '')}", file=sys.stderr)
            return 2
        batch = reply.json()["batch_id"]
        while True:
            try:
                result = api.get(f"/api/pipeline/runs/{batch}").raise_for_status().json()
            except httpx.TransportError:  # kopan bağlantı build'i düşürmesin; süre sınırı geçerli
                result = {"done": False}
            if result["done"]:
                break
            if time.monotonic() > deadline:
                print("BAŞARISIZ: süre doldu", file=sys.stderr)
                return 1
            time.sleep(5)
    if junit:
        junit.write_text(result["junit"], encoding="utf-8")
    print(f"{result['passed']}/{result['total']} koşum geçti")
    if result["skipped"]:
        print(f"BAŞARISIZ: onaysız olduğu için koşulmadı: {', '.join(result['skipped'])}")
    return 0 if result["ok"] else 1


def record_scenario(url: str, out: Path, name: str) -> int:
    if out.exists():
        print(f"HATA: dosya zaten var: {out}", file=sys.stderr)
        return 2
    print("Tarayıcıda işlemleri yapın. Doğrulama için Alt + tıklayın. Bitince pencereyi kapatın.")
    try:
        source = record(common.load_config(), url, name, common.ROOT / "artifacts" / "record")
    except (OSError, ValueError, Error) as exc:
        print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
        return 2
    out.write_text(source, encoding="utf-8")
    print(f"Kaydedildi: {out}\nYazılan değerleri kontrol edin: gerçek müşteri verisi dosyada kalmamalı.")
    return 0

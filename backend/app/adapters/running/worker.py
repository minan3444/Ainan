"""Kuyruktaki koşumları çalıştırır; server_parallel kadar koşucu aynı anda çalışır."""
import threading
import time
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters.access import directory, security
from app.adapters.connectors import notify, plugins
from app.adapters.access.vault import Vault
from app.adapters.persistence import datasources, inventory, library, planning, repository, retention
from app.adapters.running import browsers, devices
from app.adapters.persistence.db import Locator, Run, now
from app.adapters.running.execution import execute
from app.adapters.ops.config import Config
from app.adapters.ops.logs import log, run_id
from tap_sdk import Registry, RunFinished


def run_one(db: sessionmaker, config: Config, artifacts,
            registry: Registry | None = None, vault: Vault | None = None) -> bool:
    """Bir iş çalıştırır. Kuyruk boşsa False döner."""
    config = inventory.effective(db, config)  # uygulamadan eklenen cihazlar dahil
    with db.begin() as session:
        run = repository.claim_next(session, platforms=devices.free_platforms(config.devices),
                                    accounts=config.accounts, browsers=browsers.installed())
        if not run:
            return False
        job, row = run.id, run.data_row or 0
        source = repository.source_of(session, run.version)
        test_id = run.version.test_id
        known = {item.step_key: item.saved for item in
                 session.scalars(select(Locator).where(Locator.test_id == test_id))}
        variables = repository.variables_of(run, config.variables)
        blocks = library.block_steps(session, run.project_id)
        account = repository.account_of(run, config.accounts)
        team, visible = run.project_id, run.visible
    run_id.set(job)
    log.info("run_started")

    def save_step(result):
        with db.begin() as session:
            repository.save_step(session, job, result.model_dump())
            current = session.get(Run, job)
            current.lease_until = now() + repository.LEASE
            return current.status == "cancelling"

    work_item = {"source": source, "variables": variables, "blocks": blocks, "row": row, "known": known,
                 "account": account, "team": team, "visible": visible}

    def query(number, step):
        return datasources.query(db, vault, team, step.source, step.value)

    status, error, learned, tries = execute(work_item, config, artifacts / job, save_step, vault and query)
    with db.begin() as session:
        status = repository.finish(session, job, status, error, tries)
        run = session.get(Run, job)
        event = RunFinished(job, run.version.test.name, status, run.batch_id)
        for step_key, saved in (learned.items() if status == "passed" else ()):
            session.merge(Locator(test_id=test_id, step_key=step_key, saved=saved))
    log.info("run_finished", extra={"data": {"status": status}})
    plugins.run_finished(registry, event)
    notify.batch_finished(db, config, event.batch_id)
    run_id.set(None)
    return True


def recheck_directory(db: sessionmaker, config: Config) -> None:
    """Dizinde kapatılan veya yetkisi değişen kullanıcıların oturumunu kapatır."""
    ldap = config.current_ldap()
    if not ldap:
        return
    with db.begin() as session:
        usernames = security.directory_sessions(session)
    for username in usernames:
        try:
            found = directory.lookup(ldap, username, security.ROLES)
        except directory.DirectoryUnavailable:
            return  # dizine ulaşılamıyorsa oturumlar korunur, sonra yeniden denenir
        with db.begin() as session:
            security.directory_refresh(session, username, found[1] if found else None)


def work(db: sessionmaker, config: Config, artifacts, stop: threading.Event,
         registry: Registry | None = None, housekeeping: bool = True, vault: Vault | None = None) -> None:
    log.info("worker_started")
    cleaned_on, checked_at = None, 0.0
    while not stop.is_set():
        try:
            if housekeeping and cleaned_on != datetime.now().date():  # günde bir kez
                cleaned_on = datetime.now().date()
                retention.clean(db, artifacts, config.retention_days)
            ldap = config.current_ldap() if housekeeping else None
            if ldap and time.monotonic() - checked_at >= ldap.recheck_minutes * 60:
                checked_at = time.monotonic()
                recheck_directory(db, config)
            if housekeeping:
                planning.run_due(db, datetime.now())  # zamanlanmış planlar (sunucu saati)
            busy = config.server_runs and run_one(db, config, artifacts, registry, vault)
        except Exception:
            log.exception("worker_error")
            busy = False
        if not busy:
            stop.wait(1)


def start_workers(db: sessionmaker, config: Config, artifacts, stop: threading.Event,
                  registry: Registry | None = None, vault: Vault | None = None) -> list[threading.Thread]:
    """Koşucu iş parçacıklarını başlatır; bakım işleri (temizlik, zamanlama) yalnız ilkinde."""
    threads = [threading.Thread(target=work, args=(db, config, artifacts, stop, registry, index == 0, vault))
               for index in range(config.server_parallel)]
    for thread in threads:
        thread.start()
    return threads

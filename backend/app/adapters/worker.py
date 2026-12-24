"""Kuyruktaki koşumları sırayla çalıştırır."""
import dataclasses
import threading
import time
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters import directory, library, planning, repository, retention, security
from app.adapters.db import Locator, Run, RunStep, now
from app.adapters.files import Config, parse_test
from app.adapters.logs import log, redact, run_id
from app.adapters.runners.web import WebRunner
from app.application.run_test import run_test


def run_one(db: sessionmaker, config: Config, artifacts) -> bool:
    """Bir iş çalıştırır. Kuyruk boşsa False döner."""
    with db.begin() as session:
        run = repository.claim_next(session)
        if not run:
            return False
        job, row = run.id, run.data_row or 0
        source = repository.source_of(session, run.version)
        test_id = run.version.test_id
        known = {item.step_key: item.saved for item in
                 session.scalars(select(Locator).where(Locator.test_id == test_id))}
        variables = {**config.variables, **run.environment.variables}
        blocks = library.block_steps(session, run.project_id)
    run_id.set(job)
    log.info("run_started")

    def save_step(result):
        with db.begin() as session:
            session.merge(RunStep(run_id=job, **result.model_dump()))
            session.get(Run, job).lease_until = now() + repository.LEASE

    error = None
    try:
        test = parse_test(source, variables, blocks=blocks, row=row)
        with WebRunner(dataclasses.replace(config, variables=variables), artifacts / job,
                       known) as runner:
            status = "passed" if run_test(test, runner, save_step) else "failed"
    except Exception as exc:  # tek bir bozuk iş worker'ı durdurmamalı
        log.exception("run_error")
        status, error = "error", redact(str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
    with db.begin() as session:
        run = session.get(Run, job)
        run.status, run.error, run.finished_at = status, error, now()
        if status == "passed":  # yalnız sağlam koşumdan öğren
            for step_key, saved in runner.learned.items():
                session.merge(Locator(test_id=test_id, step_key=step_key, saved=saved))
    log.info("run_finished", extra={"data": {"status": status}})
    run_id.set(None)
    return True


def recheck_directory(db: sessionmaker, config: Config) -> None:
    """Dizinde kapatılan veya yetkisi değişen kullanıcıların oturumunu kapatır."""
    with db.begin() as session:
        usernames = security.directory_sessions(session)
    for username in usernames:
        try:
            found = directory.lookup(config.ldap, username, security.ROLES)
        except directory.DirectoryUnavailable:
            return  # dizine ulaşılamıyorsa oturumlar korunur, sonra yeniden denenir
        with db.begin() as session:
            security.directory_refresh(session, username, found[1] if found else None)


def work(db: sessionmaker, config: Config, artifacts, stop: threading.Event) -> None:
    log.info("worker_started")
    cleaned_on, checked_at = None, 0.0
    while not stop.is_set():
        try:
            if cleaned_on != datetime.now().date():  # günde bir kez
                cleaned_on = datetime.now().date()
                retention.clean(db, artifacts, config.retention_days)
            if config.ldap and time.monotonic() - checked_at >= config.ldap.recheck_minutes * 60:
                checked_at = time.monotonic()
                recheck_directory(db, config)
            planning.run_due(db, datetime.now())  # zamanlanmış planlar (sunucu saati)
            busy = run_one(db, config, artifacts)
        except Exception:
            log.exception("worker_error")
            busy = False
        if not busy:
            stop.wait(1)

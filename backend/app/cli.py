"""Komutlar (çıkış kodu: 0 başarılı, 1 test kaldı, 2 hata)
  tap run tests/login.yaml             dosyadan tek test koş
  tap init                             veritabanını kur / güncelle
  tap user <ad> --role admin           kullanıcı ekle (parola sorulur)
  tap serve                            dashboard + worker (http://127.0.0.1:8000)
  tap db                               veritabanı bağlantısını dene (ayarlar: .env)
"""
import argparse
import getpass
import os
import sys
import threading
import uuid
from pathlib import Path

import uvicorn
import yaml
from dotenv import load_dotenv
from playwright.sync_api import Error
from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from app.adapters import audit, database, repository, security
from app.adapters.db import connect, migrate
from app.adapters.files import ROOT, load_config, load_test
from app.adapters.logs import log, redact, run_id, setup_logging
from app.adapters.runners.web import WebRunner
from app.adapters.vault import Vault
from app.adapters.worker import work
from app.api.main import create_app
from app.application.run_test import run_test


def _show(r):
    print(f"  {'PASS' if r.passed else 'FAIL'}  {r.number}. {r.description}")
    if r.error:
        print(f"        neden: {r.error}")
    if r.screenshot:
        print(f"        ekran görüntüsü: {r.screenshot}")


def database_url() -> URL:
    return database.database_url(os.environ, ROOT)


def check_database() -> int:
    url = database_url()
    where = url.database or url.query.get("service_name")
    if url.host:
        where = f"{url.host}:{url.port}/{where}"
    print(f"Veritabanı: {url.get_backend_name()}  {where}")
    with connect(url).begin() as db:
        db.execute(text("SELECT 1 FROM dual" if url.get_backend_name() == "oracle" else "SELECT 1"))
    print("Bağlantı başarılı.")
    return 0


def init() -> int:
    url = database_url()
    migrate(url)
    with connect(url).begin() as db:
        repository.seed(db, (ROOT / "backend/tests/fixtures/demo_login.html").as_uri())
    print("Veritabanı hazır.")
    return 0


def add_user(username: str, role: str) -> int:
    password = getpass.getpass("Parola: ")
    if password != getpass.getpass("Parola (tekrar): "):
        print("HATA: parolalar aynı değil", file=sys.stderr)
        return 2
    try:
        with connect(database_url()).begin() as db:
            security.create_user(db, username, password, role)
            audit.record(db, f"cli:{getpass.getuser()}", "user.created", username=username, role=role)
    except ValueError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2
    print(f"Kullanıcı eklendi: {username} ({role})")
    return 0


def serve(port: int) -> int:
    init()
    db, config, artifacts = connect(database_url()), load_config(), ROOT / "artifacts"
    stop = threading.Event()
    worker = threading.Thread(target=work, args=(db, config, artifacts, stop))
    worker.start()
    print(f"Dashboard: http://127.0.0.1:{port}   (durdurmak için Ctrl+C)")
    try:
        app = create_app(db, artifacts, ["127.0.0.1", "localhost"], config,
                         Vault(ROOT / "data" / "master.key"))
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    finally:
        stop.set()
        worker.join()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tap")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run").add_argument("test", type=Path)
    commands.add_parser("init")
    user = commands.add_parser("user")
    user.add_argument("username")
    user.add_argument("--role", choices=security.ROLES, default="viewer")
    commands.add_parser("serve").add_argument("--port", type=int, default=8000)
    commands.add_parser("db")
    args = parser.parse_args(argv)
    load_dotenv(ROOT / ".env")  # var olan ortam değişkenleri ezilmez
    database_commands = {"init": init, "db": check_database,
                         "user": lambda: add_user(args.username, args.role)}
    if args.command in database_commands:
        try:
            return database_commands[args.command]()
        except (ValueError, SQLAlchemyError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    setup_logging(ROOT / "logs")
    if args.command == "serve":
        return serve(args.port)
    try:
        run_id.set(uuid.uuid4().hex)
        config = load_config()
        test = load_test(args.test, config.variables)
        print(f"Test: {test.name}")
        log.info("run_started", extra={"data": {"test": test.name}})
        with WebRunner(config, ROOT / "artifacts" / run_id.get()) as runner:
            passed = run_test(test, runner, _show)
        log.info("run_finished", extra={"data": {"test": test.name, "passed": passed}})
    except (OSError, ValueError, yaml.YAMLError, Error) as exc:
        # pydantic'in ValidationError'ı ValueError'dur; girilen değerleri yazdırma.
        errors = getattr(exc, "errors", None)
        message = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in errors()) \
            if callable(errors) else str(exc).splitlines()[0]
        log.error("run_error", extra={"data": {"type": type(exc).__name__, "message": message}})
        print(f"HATA: {message}", file=sys.stderr)
        return 2
    for url in dict.fromkeys(runner.blocked):
        print(f"  UYARI engellenen istek: {url}")
    print("SONUÇ: GEÇTİ" if passed else "SONUÇ: KALDI")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

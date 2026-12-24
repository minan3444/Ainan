"""Komutlar (çıkış kodu: 0 başarılı, 1 test kaldı, 2 hata)
  tap run tests/login.yaml             dosyadan tek test koş
  tap init                             veritabanını kur / güncelle
  tap user <ad> --role admin           kullanıcı ekle (parola sorulur)
  tap serve                            dashboard + worker (http://127.0.0.1:8000)
  tap db                               veritabanı bağlantısını dene (ayarlar: .env)
  tap plan "<ad>" [--junit rapor.xml]  planı hemen koş (CI/CD için)
  tap cleanup                          saklama süresi dolan ekran görüntülerini sil
  tap ldap [kullanıcı]                 LDAP ayarını ve bir kullanıcının rolünü dene
"""
import argparse
import getpass
import os
import sys
import threading
import time
import uuid
from pathlib import Path

import uvicorn
import yaml
from dotenv import load_dotenv
from playwright.sync_api import Error
from sqlalchemy import select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from app.adapters import audit, database, directory, planning, report, repository, retention, security
from app.adapters.db import Plan, Run, connect, migrate
from app.adapters.files import ROOT, load_config, load_test
from app.adapters.logs import log, redact, run_id, setup_logging
from app.adapters.runners.web import WebRunner
from app.adapters.vault import Vault
from app.adapters.worker import run_one, work
from app.api.main import create_app
from app.application.run_test import run_test


def _show(r):
    print(f"  {'PASS' if r.passed else 'FAIL'}  {r.number}. {r.description}")
    if r.error:
        print(f"        neden: {r.error}")
    if r.healed:
        print(f"        iyileştirildi, yedek seçici: {r.healed}")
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


def run_plan(name: str, junit: Path | None) -> int:
    init()
    db, config = connect(database_url()), load_config()
    db.configure(info={"four_eyes": config.four_eyes})
    with db.begin() as session:
        plan = session.scalar(select(Plan).where(Plan.name == name))
        if not plan:
            print(f"HATA: plan bulunamadı: {name}", file=sys.stderr)
            return 2
        queued = planning.run_plan(session, f"cli:{getpass.getuser()}", plan.id)
        batch, not_run = queued.id, list(queued.skipped or [])
    while True:
        while run_one(db, config, ROOT / "artifacts"):
            pass
        with db.begin() as session:  # başka bir worker'ın aldığı işleri bekle
            statuses = session.scalars(select(Run.status).where(Run.batch_id == batch)).all()
        if not {"queued", "running"} & set(statuses):
            break
        time.sleep(1)
    if junit:
        with db.begin() as session:
            junit.write_text(report.junit(session, batch), encoding="utf-8")
    print(f"{statuses.count('passed')}/{len(statuses)} koşum geçti")
    if not_run:
        print(f"BAŞARISIZ: onaysız olduğu için koşulmadı: {', '.join(not_run)}")
    return 0 if set(statuses) == {"passed"} and not not_run else 1


def cleanup() -> int:
    days = load_config().retention_days
    count = retention.clean(connect(database_url()), ROOT / "artifacts", days)
    print("Saklama süresi ayarlı değil (config/tap.yaml: retention_days)." if days <= 0
          else f"{count} koşumun görüntüleri silindi ({days} günden eski).")
    return 0


def check_ldap(username: str | None) -> int:
    settings = load_config().ldap
    if not settings:
        print("LDAP kapalı (config/tap.yaml: ldap.url boş).")
        return 2
    try:
        found = directory.lookup(settings, username or "-", security.ROLES)
    except (directory.DirectoryUnavailable, ValueError) as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2
    print("Servis hesabı bağlandı.")
    if not username:
        return 0
    if not found:
        print(f"{username}: bulunamadı, kapalı veya rol veren bir grupta değil")
        return 1
    print(f"{username}: rol={found[1].role}, ekipler={', '.join(found[1].teams) or '-'}")
    return 0


def serve(port: int) -> int:
    init()
    db, config, artifacts = connect(database_url()), load_config(), ROOT / "artifacts"
    db.configure(info={"four_eyes": config.four_eyes})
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
    commands.add_parser("cleanup")
    commands.add_parser("ldap").add_argument("username", nargs="?")
    plan_command = commands.add_parser("plan")
    plan_command.add_argument("name")
    plan_command.add_argument("--junit", type=Path)
    args = parser.parse_args(argv)
    load_dotenv(ROOT / ".env")  # var olan ortam değişkenleri ezilmez
    database_commands = {"init": init, "db": check_database, "cleanup": cleanup,
                         "user": lambda: add_user(args.username, args.role)}
    if args.command in database_commands:
        try:
            return database_commands[args.command]()
        except (ValueError, SQLAlchemyError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    setup_logging(ROOT / "logs")
    if args.command == "ldap":
        return check_ldap(args.username)
    if args.command == "serve":
        return serve(args.port)
    if args.command == "plan":
        try:
            return run_plan(args.name, args.junit)
        except (OSError, ValueError, LookupError, SQLAlchemyError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    try:
        run_id.set(uuid.uuid4().hex)
        config = load_config()
        test = load_test(args.test, config.variables)
        print(f"Test: {test.name}")
        log.info("run_started", extra={"data": {"test": test.name}})
        passed, blocked = True, []
        for row in range(max(1, len(test.data))):
            if test.data:
                print(f"Veri satırı {row + 1}/{len(test.data)}")
            artifacts = ROOT / "artifacts" / run_id.get() / str(row + 1)
            with WebRunner(config, artifacts) as runner:
                passed &= run_test(load_test(args.test, config.variables, row), runner, _show)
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


if __name__ == "__main__":
    sys.exit(main())

"""Komutlar (çıkış kodu: 0 başarılı, 1 test kaldı, 2 hata)
  tap run examples/login.yaml             dosyadan tek test koş
  tap init                             veritabanını kur / güncelle
  tap user <ad> --role admin           kullanıcı ekle (parola sorulur)
  tap serve                            dashboard + worker (http://127.0.0.1:8000)
  tap db                               veritabanı bağlantısını dene (ayarlar: .env)
  tap plan "<ad>" [--junit rapor.xml]  planı hemen koş (CI/CD için)
  tap cleanup                          saklama süresi dolan ekran görüntülerini sil
  tap plugins                          eklenti dosya özetlerini göster
  tap ldap [kullanıcı]                 LDAP ayarını ve bir kullanıcının rolünü dene
  tap agent --server https://...       bu makineyi koşum ajanı yap (anahtar: TAP_AGENT_TOKEN)
  tap plan "<ad>" --server https://... planı merkezde koştur (anahtar: TAP_PIPELINE_TOKEN)
  tap serve --host 0.0.0.0 --cert sunucu.pem --key sunucu.key
"""
import argparse
import getpass
import json
import os
import sqlite3
import sys
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

import httpx
import uvicorn
import yaml
from dotenv import load_dotenv
from playwright.sync_api import Error
from sqlalchemy import select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from app.adapters.running import agent as agent_client
from app.adapters.access import audit, directory, security
from app.adapters.assistant import ai
from app.adapters.connectors import integrations, plugins
from app.adapters.ops import backup, report
from app.adapters.persistence import database, planning, repository, retention
from app.adapters.persistence.db import Plan, Run, connect, migrate
from app.adapters.assistant.llm import LLMError
from app.adapters.running.recorder import record
from app.adapters.running.execution import open_runner
from app.adapters.ops.files import ROOT, load_config, load_test
from app.adapters.ops.logs import log, redact, register_secret, run_id, setup_logging
from app.adapters.access.vault import Vault
from app.adapters.running.worker import run_one, start_workers
from app.api.main import create_app
from app.adapters.access import license
from app.application import evaluate
from app.domain import features
from app.application.run_test import run_test


def _show(r):
    print(f"  {'PASS' if r.passed else 'FAIL'}  {r.number}. {r.description}")
    if r.error:
        print(f"        neden: {r.error}")
    if r.evidence:
        print("        " + r.evidence.replace("\n", "\n        "))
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


NO_WORKER_SECONDS = 120


def run_plan(name: str, junit: Path | None) -> int:
    init()
    db, config = connect(database_url()), load_config()
    db.configure(info={"four_eyes": config.four_eyes})
    registry = plugins.load(ROOT / "plugins", config.plugins)
    config = integrations.connect_events(db, config, Vault(ROOT / "data" / "master.key"), registry)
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
        while run_one(db, config, ROOT / "artifacts", registry):
            idle_since = time.monotonic()
        with db.begin() as session:  # başka bir worker'ın aldığı işleri bekle
            statuses = session.scalars(select(Run.status).where(Run.batch_id == batch)).all()
        if not {"queued", "running"} & set(statuses):
            break
        if "running" in statuses:
            idle_since = time.monotonic()
        elif time.monotonic() - idle_since > NO_WORKER_SECONDS:
            print("HATA: sıradaki koşumları alacak makine yok (mobil cihaz veya hedef makine)",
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


def licensing(args) -> int:
    try:
        if args.action == "keygen":
            if not args.folder:
                raise ValueError("--folder verin (depo dışında, güvenli bir yer)")
            print(f"license_public_key: {license.keygen(args.folder)}")
            print("Özel anahtarı kimseyle paylaşmayın ve depoya koymayın.")
        elif args.action == "sign":
            if not all((args.key, args.customer, args.package, args.expires)):
                raise ValueError("--key --customer --package --expires gerekli")
            print(license.sign(args.key, args.customer, args.package, args.expires))
        else:
            print("Açık özellikler:", ", ".join(sorted(load_config().features)) or "yalnız temel ürün")
    except (ValueError, OSError) as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2
    return 0


def evaluate_ai() -> int:
    """Kayıtlı sağlayıcıyla altın veri setini koşar (model başına 20 istek; ücretli olabilir)."""
    db, config = connect(database_url()), load_config()
    try:
        with db.begin() as session:
            model = ai.load_provider(session, Vault(ROOT / "data" / "master.key"),
                                     config.llm_allowed_urls, config.llm_ca_file)
        complete = evaluate.patient(model.complete, LLMError)
        report = evaluate.evaluate(complete, progress=print)
        healing = evaluate.evaluate_healing(complete)
        print(f"Öneri doğruluğu · {healing['prompt']}: {healing['passed']}/{healing['total']}")
        report["healing"] = healing
    except LLMError as exc:
        print(f"HATA: {redact(str(exc))}", file=sys.stderr)
        return 2
    print(f"{model.model} · {report['prompt']}: {report['passed']}/{report['total']} "
          f"(%{100 * report['passed'] // report['total']})")
    (ROOT / "logs" / "eval.jsonl").parent.mkdir(exist_ok=True)
    with (ROOT / "logs" / "eval.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"),
                              "model": model.model, **report}, ensure_ascii=False) + "\n")
    return 0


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


def agent(server: str, slots: int, ca_file: str | None, recording: bool = False) -> int:
    token = os.environ.get("TAP_AGENT_TOKEN", "")
    if not token:
        print("HATA: TAP_AGENT_TOKEN tanımlı değil (.env dosyasına yazın)", file=sys.stderr)
        return 2
    register_secret(token)
    setup_logging(ROOT / "logs")
    print(f"Ajan çalışıyor: {server}  ({slots} tarayıcı; durdurmak için Ctrl+C)")
    try:
        agent_client.work(server, token, load_config(), threading.Event(), slots, ca_file, recording)
    except KeyboardInterrupt:
        pass
    return 0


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


def serve(port: int, host: str = "127.0.0.1", cert: Path | None = None,
          key: Path | None = None) -> int:
    local = host in ("127.0.0.1", "localhost", "::1")
    if not local and not (cert and key):
        print("HATA: ağa açmak için HTTPS şart: --cert ve --key verin", file=sys.stderr)
        return 2
    init()
    db, config, artifacts = connect(database_url()), load_config(), ROOT / "artifacts"
    db.configure(info={"four_eyes": config.four_eyes})
    stop = threading.Event()
    registry = plugins.load(ROOT / "plugins", config.plugins)
    vault = Vault(ROOT / "data" / "master.key")
    config = integrations.connect_events(db, config, vault, registry)
    workers = start_workers(db, config, artifacts, stop, registry)
    names = ["127.0.0.1", "localhost", *config.server_names]
    scheme = "https" if cert else "http"
    print(f"Dashboard: {scheme}://{config.server_names[-1] if config.server_names and host not in names[:2] else host}:{port}   (durdurmak için Ctrl+C)")
    try:
        app = create_app(db, artifacts, names, config,
                         vault, registry)
        uvicorn.run(app, host=host, port=port, log_level="warning", server_header=False,
                    ssl_certfile=cert, ssl_keyfile=key)
    finally:
        stop.set()
        for worker in workers:
            worker.join()
    return 0


def record_scenario(url: str, out: Path, name: str) -> int:
    if out.exists():
        print(f"HATA: dosya zaten var: {out}", file=sys.stderr)
        return 2
    print("Tarayıcıda işlemleri yapın. Doğrulama için Alt + tıklayın. Bitince pencereyi kapatın.")
    try:
        source = record(load_config(), url, name, ROOT / "artifacts" / "record")
    except (OSError, ValueError, Error) as exc:
        print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
        return 2
    out.write_text(source, encoding="utf-8")
    print(f"Kaydedildi: {out}\nYazılan değerleri kontrol edin: gerçek müşteri verisi dosyada kalmamalı.")
    return 0


def backup_data(folder: Path, with_key: bool) -> int:
    url = database_url()
    out = backup.create(ROOT, url, folder, with_key)
    print(f"Yedek alındı: {out}")
    if not url.drivername.startswith("sqlite"):
        print("UYARI: sunucu veritabanı yedeğe GİRMEDİ; veritabanının kendi yedekleme aracını kullanın.")
    if not with_key:
        print("Ana anahtar (data/master.key veya TAP_MASTER_KEY) yedekte yok; ayrıca saklayın.")
    print("Yedek, ekran görüntüleri içerir: yetkisiz kişilerin erişemeyeceği bir yerde tutun.")
    return 0


def restore_data(source: Path, force: bool) -> int:
    count = backup.restore(ROOT, database_url(), source, force)
    print(f"{count} dosya geri yüklendi. Şimdi: tap init")
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Türkçe Windows konsolunda ✓ gibi işaretler çökmesin
        getattr(stream, "reconfigure", lambda **_: None)(errors="replace")
    parser = argparse.ArgumentParser(prog="tap")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run").add_argument("test", type=Path)
    commands.add_parser("init")
    user = commands.add_parser("user")
    user.add_argument("username")
    user.add_argument("--role", choices=security.ROLES, default="viewer")
    server_command = commands.add_parser("serve")
    server_command.add_argument("--port", type=int, default=8000)
    server_command.add_argument("--host", default="127.0.0.1")
    server_command.add_argument("--cert", type=Path)
    server_command.add_argument("--key", type=Path)
    commands.add_parser("db")
    commands.add_parser("eval", help="yapay zekâ taslak kalitesini altın veri setiyle ölç")
    commands.add_parser("cleanup")
    commands.add_parser("plugins")
    license_command = commands.add_parser("license", help="lisans durumu; keygen / sign satıcı içindir")
    license_command.add_argument("action", nargs="?", choices=("keygen", "sign"))
    license_command.add_argument("--folder", type=Path, help="keygen: özel anahtarın yazılacağı klasör")
    license_command.add_argument("--key", type=Path, help="sign: özel anahtar dosyası")
    license_command.add_argument("--customer")
    license_command.add_argument("--package", choices=tuple(features.PACKAGES))
    license_command.add_argument("--expires", help="YYYY-AA-GG")
    backup_command = commands.add_parser("backup", help="veritabanı ve kanıtları yedekle")
    backup_command.add_argument("folder", type=Path)
    backup_command.add_argument("--with-key", action="store_true", help="ana anahtarı da koy (güvenli yere)")
    restore_command = commands.add_parser("restore", help="yedekten geri yükle (uygulama kapalıyken)")
    restore_command.add_argument("file", type=Path)
    restore_command.add_argument("--force", action="store_true")
    commands.add_parser("ldap").add_argument("username", nargs="?")
    plan_command = commands.add_parser("plan")
    plan_command.add_argument("name")
    plan_command.add_argument("--junit", type=Path)
    plan_command.add_argument("--server")
    plan_command.add_argument("--timeout", type=int, default=60, help="dakika")
    plan_command.add_argument("--ca")
    record_command = commands.add_parser("record", help="tarayıcıda yaparak senaryo oluştur")
    record_command.add_argument("url")
    record_command.add_argument("--out", type=Path, required=True)
    record_command.add_argument("--name", default="Kaydedilen senaryo")
    agent_command = commands.add_parser("agent")
    agent_command.add_argument("--server", required=True)
    agent_command.add_argument("--slots", type=int, default=1, choices=range(1, 9))
    agent_command.add_argument("--ca")
    agent_command.add_argument("--record", action="store_true",
                               help="uygulamadan istenen kayıtlar bu bilgisayarda açılsın")
    args = parser.parse_args(argv)
    load_dotenv(ROOT / ".env")  # var olan ortam değişkenleri ezilmez
    database_commands = {"init": init, "db": check_database,
                         "backup": lambda: backup_data(args.folder, args.with_key),
                         "restore": lambda: restore_data(args.file, args.force), "cleanup": cleanup,
                         "user": lambda: add_user(args.username, args.role)}
    if args.command in database_commands:
        try:
            return database_commands[args.command]()
        except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile, SQLAlchemyError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    if args.command == "agent":
        try:
            return agent(args.server, args.slots, args.ca, args.record)
        except (OSError, ValueError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    setup_logging(ROOT / "logs")
    if args.command == "plugins":  # ayara yazılacak özetler
        for folder in sorted((ROOT / "plugins").glob("*/main.py")):
            print(f"  {folder.parent.name}: {plugins.digest(folder.parent)}")
        return 0
    if args.command == "eval":
        return evaluate_ai()
    if args.command == "license":
        return licensing(args)
    if args.command == "ldap":
        return check_ldap(args.username)
    if args.command == "record":
        return record_scenario(args.url, args.out, args.name)
    if args.command == "serve":
        return serve(args.port, args.host, args.cert, args.key)
    if args.command == "plan":
        try:
            if args.server:
                return remote_plan(args.name, args.server, args.junit, args.timeout, args.ca)
            return run_plan(args.name, args.junit)
        except (OSError, ValueError, LookupError, SQLAlchemyError, httpx.HTTPError) as exc:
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
            with open_runner(config, test.platform, artifacts) as runner:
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

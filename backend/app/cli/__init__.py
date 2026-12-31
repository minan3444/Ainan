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
import sqlite3
import sys
import zipfile
from pathlib import Path

import httpx
from dotenv import load_dotenv
from sqlalchemy.exc import SQLAlchemyError

from app.adapters.access import security
from app.adapters.ops.logs import redact, setup_logging
from app.cli import admin, assistant, common, execution, network, server
from app.cli.server import serve
from app.domain import features

__all__ = ["main", "serve"]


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
    commands.add_parser("ag", help="ağa açmak için sertifika ve uzak makine paketi hazırla")
    commands.add_parser("uzak-makine", help="bu bilgisayarı koşum makinesi yap (ilk seferde sorar)")
    commands.add_parser("eval", help="yapay zekâ taslak kalitesini altın veri setiyle ölç")
    commands.add_parser("cleanup")
    delete_command = commands.add_parser("temizle", help="testleri sil (uygulama kapalıyken)")
    which = delete_command.add_mutually_exclusive_group(required=True)
    which.add_argument("--etiket", help="yalnız bu etiketli testler")
    which.add_argument("--hepsi", action="store_true", help="bütün testler")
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
    load_dotenv(common.ROOT / ".env")  # var olan ortam değişkenleri ezilmez
    database_commands = {"init": admin.init, "db": admin.check_database,
                         "backup": lambda: admin.backup_data(args.folder, args.with_key),
                         "restore": lambda: admin.restore_data(args.file, args.force), "cleanup": admin.cleanup,
                         "temizle": lambda: admin.delete_tests(args.etiket),
                         "user": lambda: admin.add_user(args.username, args.role)}
    if args.command in database_commands:
        try:
            return database_commands[args.command]()
        except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile, SQLAlchemyError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    if args.command == "agent":
        try:
            return server.agent(args.server, args.slots, args.ca, args.record)
        except (OSError, ValueError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    if args.command in ("ag", "uzak-makine"):
        try:
            return network.prepare() if args.command == "ag" else network.remote_machine()
        except (OSError, ValueError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    setup_logging(common.ROOT / "logs")
    if args.command == "plugins":
        return admin.plugin_digests()
    if args.command == "eval":
        return assistant.evaluate_ai()
    if args.command == "license":
        return admin.licensing(args)
    if args.command == "ldap":
        return admin.check_ldap(args.username)
    if args.command == "record":
        return execution.record_scenario(args.url, args.out, args.name)
    if args.command == "serve":
        return server.serve(args.port, args.host, args.cert, args.key)
    if args.command == "plan":
        try:
            if args.server:
                return execution.remote_plan(args.name, args.server, args.junit, args.timeout, args.ca)
            return execution.run_plan(args.name, args.junit)
        except (OSError, ValueError, LookupError, SQLAlchemyError, httpx.HTTPError) as exc:
            print(f"HATA: {redact(str(exc).splitlines()[0])}", file=sys.stderr)
            return 2
    return execution.run_file(args.test)

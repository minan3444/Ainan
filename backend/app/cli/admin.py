"""Kurulum ve bakım komutları: veritabanı, kullanıcı, lisans, LDAP, temizlik, yedek."""
import getpass
import sys
from pathlib import Path

from sqlalchemy import select, text

from app.adapters.access import audit, directory, license, security
from app.adapters.connectors import plugins
from app.adapters.ops import backup
from app.adapters.persistence import repository, retention
from app.adapters.persistence.db import Test, among, connect, migrate
from app.cli import common


def check_database() -> int:
    url = common.database_url()
    where = url.database or url.query.get("service_name")
    if url.host:
        where = f"{url.host}:{url.port}/{where}"
    print(f"Veritabanı: {url.get_backend_name()}  {where}")
    with connect(url).begin() as db:
        db.execute(text("SELECT 1 FROM dual" if url.get_backend_name() == "oracle" else "SELECT 1"))
    print("Bağlantı başarılı.")
    return 0


def init() -> int:
    url = common.database_url()
    migrate(url)
    with connect(url).begin() as db:
        repository.seed(db, (common.ROOT / "backend/tests/fixtures/demo_login.html").as_uri())
    print("Veritabanı hazır.")
    return 0


def add_user(username: str, role: str) -> int:
    password = getpass.getpass("Parola: ")
    if password != getpass.getpass("Parola (tekrar): "):
        print("HATA: parolalar aynı değil", file=sys.stderr)
        return 2
    try:
        with connect(common.database_url()).begin() as db:
            security.create_user(db, username, password, role)
            audit.record(db, f"cli:{getpass.getuser()}", "user.created", username=username, role=role)
    except ValueError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2
    print(f"Kullanıcı eklendi: {username} ({role})")
    return 0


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
            print("Açık özellikler:", ", ".join(sorted(common.load_config().features)) or "yalnız temel ürün")
    except (ValueError, OSError) as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2
    return 0


def cleanup() -> int:
    days = common.load_config().retention_days
    count = retention.clean(connect(common.database_url()), common.ROOT / "artifacts", days)
    print("Saklama süresi ayarlı değil (config/tap.yaml: retention_days)." if days <= 0
          else f"{count} koşumun görüntüleri silindi ({days} günden eski).")
    return 0


def check_ldap(username: str | None) -> int:
    settings = common.load_config().ldap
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


def backup_data(folder: Path, with_key: bool) -> int:
    url = common.database_url()
    out = backup.create(common.ROOT, url, folder, with_key)
    print(f"Yedek alındı: {out}")
    if not url.drivername.startswith("sqlite"):
        print("UYARI: sunucu veritabanı yedeğe GİRMEDİ; veritabanının kendi yedekleme aracını kullanın.")
    if not with_key:
        print("Ana anahtar (data/master.key veya TAP_MASTER_KEY) yedekte yok; ayrıca saklayın.")
    print("Yedek, ekran görüntüleri içerir: yetkisiz kişilerin erişemeyeceği bir yerde tutun.")
    return 0


def restore_data(source: Path, force: bool) -> int:
    count = backup.restore(common.ROOT, common.database_url(), source, force)
    print(f"{count} dosya geri yüklendi. Şimdi: tap init")
    return 0


def delete_tests(tag: str | None) -> int:
    """tag None: bütün testler. SIL yazılmadan hiçbir şey silinmez; silmeden önce yedek alınır."""
    url = common.database_url()
    db = connect(url)
    with db() as session:
        found = [t.id for t in session.scalars(select(Test)) if tag is None or tag in t.tags]
    what = "BÜTÜN testler" if tag is None else f'"{tag}" etiketli testler'
    if not found:
        print(f"Silinecek test yok ({what}).")
        return 0
    print(f"{what}: {len(found)} test, koşum geçmişi ve ekran görüntüleriyle silinecek.")
    try:
        answer = input("Silmek için SIL yazıp Enter'a basın (vazgeçmek için yalnız Enter): ")
    except EOFError:
        answer = ""
    if answer.strip().upper().replace("İ", "I") != "SIL":
        print("Vazgeçildi; hiçbir şey silinmedi.")
        return 0
    folder = common.ROOT / "data" / "yedek"
    backup_data(folder, False)
    for old in sorted(folder.glob("tap-yedek-*.zip"))[:-3]:  # son 3 yedek kalır
        old.unlink()
    with db.begin() as session:
        tests = list(session.scalars(select(Test).where(among(Test.id, found))))
        runs = retention.delete_tests(session, f"cli:{getpass.getuser()}", tests, stopped=True)
    retention.remove_artifacts(common.ROOT / "artifacts", runs)
    print(f"Silindi: {len(found)} test, {len(runs)} koşum.")
    return 0


def plugin_digests() -> int:  # ayara yazılacak özetler
    for folder in sorted((common.ROOT / "plugins").glob("*/main.py")):
        print(f"  {folder.parent.name}: {plugins.digest(folder.parent)}")
    return 0

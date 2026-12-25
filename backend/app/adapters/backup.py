"""Yedek alma ve geri yükleme (SQLite + koşum kanıtları).

Ana anahtar (data/master.key) varsayılan olarak yedeğe girmez: veritabanıyla aynı dosyada
durursa şifrelemenin anlamı kalmaz. Ayrı ve güvenli bir yerde saklanmalıdır.
"""
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import URL

DATABASE, KEY, CONFIG = "database.sqlite", "master.key", "config/tap.yaml"


def _copy_sqlite(source: Path, target: Path) -> None:
    """Uygulama çalışırken de tutarlı kopya alır."""
    src, dst = sqlite3.connect(source), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()


def create(root: Path, url: URL, folder: Path, with_key: bool = False) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"tap-yedek-{datetime.now():%Y%m%d-%H%M%S}.zip"
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as archive, tempfile.TemporaryDirectory() as tmp:
        if url.drivername.startswith("sqlite"):
            copy = Path(tmp) / DATABASE
            _copy_sqlite(Path(url.database), copy)
            archive.write(copy, DATABASE)
        for path in sorted((root / "artifacts").rglob("*")):
            if path.is_file() and not path.is_symlink():
                archive.write(path, path.relative_to(root).as_posix())
        if (root / CONFIG).is_file():
            archive.write(root / CONFIG, CONFIG)  # yalnız bakmak için; geri yüklemede yazılmaz
        if with_key and (root / "data" / KEY).is_file():
            archive.write(root / "data" / KEY, KEY)
    return out


def _target(root: Path, url: URL, name: str) -> Path | None:
    if name == DATABASE:
        return Path(url.database) if url.drivername.startswith("sqlite") else None
    if name == KEY:
        return root / "data" / KEY
    if name.startswith("artifacts/") and not name.endswith("/"):
        path = (root / name).resolve()
        if not path.is_relative_to((root / "artifacts").resolve()):
            raise ValueError("yedek dosyasında geçersiz yol var")
        return path
    return None


def restore(root: Path, url: URL, source: Path, force: bool = False) -> int:
    """Geri yüklenen dosya sayısı. Uygulama kapalıyken çalıştırılmalıdır."""
    with zipfile.ZipFile(source) as archive:
        plan = [(name, target) for name in archive.namelist()
                if (target := _target(root, url, name))]
        if not plan:
            raise ValueError("bu dosyada geri yüklenecek bir şey yok")
        existing = [t for name, t in plan if name in (DATABASE, KEY) and t.exists()]
        if existing and not force:
            raise ValueError("veritabanı zaten var; üzerine yazmak için --force (eskisi .eski olarak saklanır)")
        for path in existing:
            path.replace(path.with_name(f"{path.name}.{datetime.now():%Y%m%d-%H%M%S}.eski"))
        for name, target in plan:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(name))
    return len(plan)

"""Arayüzden eklenen izinli sunucular.

Dosyadaki listeler (config/tap.yaml) her zaman geçerlidir. Buradaki kayıtlar yalnız
allowlist_editable açıksa eklenir ve dikkate alınır. Uzak makineler kendi dosyalarını kullanır.
"""
import ipaddress
import re
import time
from urllib.parse import urlsplit

from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.access import audit
from app.adapters.persistence.db import AllowedHost

KINDS = ("test", "integration")  # test edilen siteler / Jira, e-posta, LDAP sunucuları
HOST = re.compile(r"(?=.{1,253}(:|$))[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?(\.[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?)*(:\d{1,5})?")
CACHE_SECONDS = 3
_version = 0  # bu süreçte yapılan değişiklik önbelleği hemen düşürür


def _changed_after_commit(db: Session) -> None:
    """Önbellek kayıt KESİNLEŞİNCE düşer; önce düşerse araya giren okuma eski listeyi saklar."""
    def bump(_session):
        global _version
        _version += 1
    event.listen(db, "after_commit", bump, once=True)


def normalize(text: str) -> str:
    """"https://Site.com/yol" -> "site.com". Geniş veya tehlikeli adres kabul edilmez."""
    value = text.strip().lower()
    if "://" in value:
        parts = urlsplit(value)
        if parts.username or parts.password:
            raise ValueError("adresin içine kullanıcı adı veya parola yazılmaz")
        value = parts.netloc
    value = value.rstrip("/").rstrip(".")
    if not HOST.fullmatch(value):
        raise ValueError(f"geçersiz adres: {text.strip()[:80]} (yalnız alan adı, ör. test.kurum.local; * kullanılmaz)")
    name = value.split(":")[0]
    if name == "localhost" or name.endswith(".localhost") or name in ("metadata", "metadata.google.internal"):
        raise ValueError(f"bu adres arayüzden eklenemez: {name}")
    last = name.rsplit(".", 1)[-1]
    if last.isdigit() or last.startswith("0x"):  # IP adresi: yalnız düz dört parçalı yazım
        try:
            address = ipaddress.IPv4Address(name)
        except ValueError:
            raise ValueError(f"geçersiz IP adresi: {name}") from None
        if address.is_loopback or address.is_link_local or address.is_unspecified or address.is_multicast:
            raise ValueError(f"bu adres arayüzden eklenemez: {name}")
    return value


def add(db: Session, actor: str, kind: str, text: str) -> int:
    """Her satır: adres [açıklama]. Biri geçersizse hiçbiri eklenmez. Eklenen sayısı döner."""
    if kind not in KINDS:
        raise ValueError("bilinmeyen liste")
    wanted = {}
    for line in filter(None, (line.strip() for line in text.splitlines())):
        address, _, note = line.partition(" ")
        wanted[normalize(address)] = note.strip()[:200]
    if not wanted:
        raise ValueError("adres girilmedi")
    existing = set(db.scalars(select(AllowedHost.host).where(AllowedHost.kind == kind)))
    new = {host: note for host, note in wanted.items() if host not in existing}
    for host, note in new.items():
        db.add(AllowedHost(host=host, kind=kind, note=note, added_by=actor))
        audit.record(db, actor, "allowlist.added", host=host, kind=kind)
    _changed_after_commit(db)
    db.flush()
    return len(new)


def update(db: Session, actor: str, key: int, kind: str, address: str, note: str) -> None:
    row = db.get(AllowedHost, key)
    if not row:
        raise LookupError("kayıt bulunamadı")
    if kind not in KINDS:
        raise ValueError("bilinmeyen liste")
    host = normalize(address)
    if db.scalar(select(AllowedHost.id).where(AllowedHost.host == host, AllowedHost.kind == kind,
                                              AllowedHost.id != key)):
        raise ValueError("bu adres bu türde zaten listede")
    audit.record(db, actor, "allowlist.updated", host=host, kind=kind, old_host=row.host, old_kind=row.kind)
    row.host, row.kind, row.note = host, kind, note.strip()[:200]
    _changed_after_commit(db)
    db.flush()


def remove(db: Session, actor: str, key: int) -> None:
    row = db.get(AllowedHost, key)
    if not row:
        raise LookupError("kayıt bulunamadı")
    audit.record(db, actor, "allowlist.removed", host=row.host, kind=row.kind)
    db.delete(row)
    _changed_after_commit(db)
    db.flush()


def reader(sessions: sessionmaker, kind: str):
    """Güncel adres kümesini veren işlev; koşum sırasında her istekte veritabanına gidilmez."""
    cache = {"at": 0.0, "version": -1, "hosts": frozenset()}

    def hosts() -> frozenset[str]:
        if cache["version"] != _version or time.monotonic() - cache["at"] > CACHE_SECONDS:
            with sessions() as db:
                found = frozenset(db.scalars(select(AllowedHost.host).where(AllowedHost.kind == kind)))
            cache.update(at=time.monotonic(), version=_version, hosts=found)
        return cache["hosts"]

    return hosts

"""LDAP / Active Directory doğrulaması.

Akış: servis hesabıyla kullanıcı aranır, sonra KULLANICININ parolasıyla bağlanılır. Rol ve ekip
grup üyeliğinden gelir; eşleşen grubu olmayan giremez. Parola hiçbir yere yazılmaz.
"""
import logging
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from ldap3 import FIRST, Connection, Server, ServerPool, Tls
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

log = logging.getLogger("tap")


# Active Directory: iç içe grup üyeliği eşleşme kuralı
IN_CHAIN = "1.2.840.113556.1.4.1941"
DISABLED = 0x2  # userAccountControl: hesap kapalı


class DirectoryUnavailable(Exception):
    """Dizine ulaşılamadı. "Kullanıcı yok" ile karıştırılmamalı."""


@dataclass(frozen=True)
class DirectorySettings:
    url: str | tuple[str, ...]            # ldaps://dc1.kurum.local veya yedekli liste
    base_dn: str
    bind_dn: str                          # salt okunur servis hesabı
    bind_password: str
    user_filter: str = "(sAMAccountName={username})"
    group_roles: Mapping[str, str] = field(default_factory=dict)  # grup DN -> rol
    group_teams: Mapping[str, str] = field(default_factory=dict)  # grup DN -> ekip adı
    ca_file: str | None = None
    nested_groups: bool = False           # yalnız Active Directory
    recheck_minutes: int = 15             # açık oturumların dizinden yeniden denetlenmesi
    start_tls: bool = False               # ldap:// üzerinden STARTTLS (parola ancak TLS kurulunca gider)


@dataclass(frozen=True)
class DirectoryUser:
    role: str
    teams: tuple[str, ...]


Opener = Callable[[str, str], "Connection | None"]


def _connect(settings: DirectorySettings) -> Opener:
    urls = [settings.url] if isinstance(settings.url, str) else list(settings.url)
    scheme = "ldap://" if settings.start_tls else "ldaps://"
    if not urls or any(not url.lower().startswith(scheme) for url in urls):
        raise ValueError(f"ldap url '{scheme}' ile başlamalı (parola açık gönderilmez)")
    tls = Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=settings.ca_file)
    servers = [Server(url, connect_timeout=5, tls=tls) for url in urls]
    target = servers[0] if len(servers) == 1 else ServerPool(servers, FIRST, active=1, exhaust=60)

    def open_as(dn: str, password: str) -> Connection | None:
        connection = Connection(target, user=dn, password=password, receive_timeout=10,
                                read_only=True, auto_referrals=False)
        if settings.start_tls:
            connection.open()
            if not connection.start_tls():  # TLS kurulamadıysa parola gönderilmez
                raise LDAPException("start_tls")
        return connection if connection.bind() else None

    return open_as


def _groups(settings: DirectorySettings, service, entry, query: str) -> set[str]:
    """Kullanıcının, ayarda adı geçen gruplardan hangilerine üye olduğu (küçük harf)."""
    attributes = entry.entry_attributes_as_dict
    direct = {g.lower() for g in attributes.get("memberOf", [])}
    if not settings.nested_groups:
        return direct
    for group in {*settings.group_roles, *settings.group_teams}:
        if group.lower() in direct:
            continue
        nested = f"(&{query}(memberOf:{IN_CHAIN}:={escape_filter_chars(group)}))"
        service.search(settings.base_dn, nested, attributes=[])
        if service.entries:
            direct.add(group.lower())
    return direct


def lookup(settings: DirectorySettings, username: str, roles: tuple[str, ...],
           connect: Opener | None = None) -> tuple[str, DirectoryUser] | None:
    """(kullanıcı DN, rol ve ekipler). Yoksa, kapalıysa veya yetkisizse None.

    Parola istemez; dizine ulaşılamazsa DirectoryUnavailable. roles: düşükten yükseğe.
    """
    if not username:
        return None
    if not settings.bind_password:
        log.error("ldap_bind_password_missing")
        raise DirectoryUnavailable("servis parolası yok")
    open_as = connect or _connect(settings)
    try:
        service = open_as(settings.bind_dn, settings.bind_password)
        if not service:
            log.error("ldap_service_bind_failed")
            raise DirectoryUnavailable("servis hesabı bağlanamadı")
        query = settings.user_filter.format(username=escape_filter_chars(username))
        service.search(settings.base_dn, query, attributes=["memberOf", "userAccountControl"])
        if len(service.entries) != 1:
            return None
        entry = service.entries[0]
        flags = entry.entry_attributes_as_dict.get("userAccountControl") or [0]
        if int(flags[0]) & DISABLED:
            return None
        dn = entry.entry_dn
        groups = _groups(settings, service, entry, query)
    except LDAPException as exc:
        log.error("ldap_error", extra={"data": {"type": type(exc).__name__}})
        raise DirectoryUnavailable(type(exc).__name__) from None
    granted = [role for group, role in settings.group_roles.items()
               if group.lower() in groups and role in roles]
    if not granted:
        return None
    teams = tuple(sorted({team for group, team in settings.group_teams.items()
                          if group.lower() in groups}))
    return dn, DirectoryUser(max(granted, key=roles.index), teams)


def authenticate(settings: DirectorySettings, username: str, password: str, roles: tuple[str, ...],
                 connect: Opener | None = None) -> DirectoryUser | None:
    """Başarılıysa rol ve ekipler; aksi halde None."""
    # Boş parola LDAP'ta "anonim bağlantı" sayılır ve başarılı görünür; asla denenmez.
    if not password:
        return None
    try:
        open_as = connect or _connect(settings)
        found = lookup(settings, username, roles, open_as)
        return found[1] if found and open_as(found[0], password) else None
    except (DirectoryUnavailable, LDAPException):
        return None

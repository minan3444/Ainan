"""LDAP / Active Directory doğrulaması.

Akış: servis hesabıyla kullanıcı aranır, sonra KULLANICININ parolasıyla bağlanılır. Rol ve ekip
grup üyeliğinden gelir; eşleşen grubu olmayan giremez. Parola hiçbir yere yazılmaz.
"""
import logging
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from ldap3 import Connection, Server, Tls
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

log = logging.getLogger("tap")


@dataclass(frozen=True)
class DirectorySettings:
    url: str                              # ldaps://dc.kurum.local
    base_dn: str
    bind_dn: str                          # salt okunur servis hesabı
    bind_password: str
    user_filter: str = "(sAMAccountName={username})"
    group_roles: Mapping[str, str] = field(default_factory=dict)  # grup DN -> rol
    group_teams: Mapping[str, str] = field(default_factory=dict)  # grup DN -> ekip adı
    ca_file: str | None = None


@dataclass(frozen=True)
class DirectoryUser:
    role: str
    teams: tuple[str, ...]


def _connect(settings: DirectorySettings) -> Callable[[str, str], Connection | None]:
    if not settings.url.lower().startswith("ldaps://"):
        raise ValueError("ldap url 'ldaps://' ile başlamalı (parola açık gönderilmez)")
    server = Server(settings.url, connect_timeout=5,
                    tls=Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=settings.ca_file))

    def open_as(dn: str, password: str) -> Connection | None:
        connection = Connection(server, user=dn, password=password, receive_timeout=10,
                                read_only=True, auto_referrals=False)
        return connection if connection.bind() else None

    return open_as


def authenticate(settings: DirectorySettings, username: str, password: str, roles: tuple[str, ...],
                 connect: Callable[[str, str], Connection | None] | None = None
                 ) -> DirectoryUser | None:
    """Başarılıysa rol ve ekipler; aksi halde None. roles: düşükten yükseğe sıralı."""
    # Boş parola LDAP'ta "anonim bağlantı" sayılır ve başarılı görünür; asla denenmez.
    if not password or not username:
        return None
    if not settings.bind_password:
        log.error("ldap_bind_password_missing")
        return None
    open_as = connect or _connect(settings)
    try:
        service = open_as(settings.bind_dn, settings.bind_password)
        if not service:
            log.error("ldap_service_bind_failed")
            return None
        query = settings.user_filter.format(username=escape_filter_chars(username))
        service.search(settings.base_dn, query, attributes=["memberOf"])
        if len(service.entries) != 1:
            return None
        entry = service.entries[0]
        if not open_as(entry.entry_dn, password):
            return None
        groups = {g.lower() for g in entry.entry_attributes_as_dict.get("memberOf", [])}
    except LDAPException as exc:
        log.error("ldap_error", extra={"data": {"type": type(exc).__name__}})
        return None
    granted = [role for group, role in settings.group_roles.items()
               if group.lower() in groups and role in roles]
    if not granted:
        return None
    teams = tuple(sorted({team for group, team in settings.group_teams.items()
                          if group.lower() in groups}))
    return DirectoryUser(max(granted, key=roles.index), teams)

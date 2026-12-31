"""Uygulamadan bağlanan dış sistemler: Jira, Teams, e-posta (SMTP) ve LDAP.

Anahtar ve parolalar şifreli saklanır, geri okunmaz, loga yazılmaz. İstek yalnız izinli
entegrasyon sunucularına gider. config/tap.yaml içindeki ldap / notify.smtp bölümü varsa
ekrandaki ayarın yerine o kullanılır.
"""
import hashlib
import smtplib
from collections.abc import Sequence
from dataclasses import replace
from urllib.parse import urlsplit

import httpx
from ldap3.core.exceptions import LDAPException
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.access import allowlist, audit, directory
from app.adapters.persistence.db import Integration
from app.adapters.access.directory import DirectorySettings, DirectoryUnavailable
from app.adapters.ops.config import Config
from app.adapters.ops.logs import log, register_secret
from app.adapters.connectors.notify import smtp_connection
from app.adapters.connectors.notify_settings import NotifySettings
from app.adapters.access.vault import Vault
from app.domain.policy import LivePolicy
from tap_sdk import Registry

NAMES = ("jira", "teams", "smtp", "ldap")
LOCAL = ("localhost", "127.0.0.1")
# Her entegrasyonda en çok iki bağlantı yolu; ikisi de şifrelidir
MODES = {"jira": ("server", "cloud"), "smtp": ("starttls", "ssl"), "ldap": ("ldaps", "starttls")}
ROLE_GROUPS = ("admin", "designer", "runner", "viewer")


def _check_host(host: str, allowed: Sequence[str]) -> str:
    if host not in [item.lower() for item in allowed]:
        raise ValueError(f"bu sunucu izinli değil: {host} (Ayarlar → İzin verilen siteler, "
                         "liste: entegrasyon sunucuları; veya config/tap.yaml → integration_hosts)")
    return host


def _host(url: str, allowed: Sequence[str]) -> str:
    """İzinli ve güvenli adresin sunucu adı; değilse ValueError (adres hata metnine yazılmaz)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" and not (parts.scheme == "http" and host in LOCAL):
        raise ValueError("adres https olmalı")
    if parts.username or parts.password:
        raise ValueError("adresin içine kullanıcı adı veya parola yazılmaz")
    return _check_host(host, allowed)


def _required(options: dict, key: str, label: str) -> str:
    value = str(options.get(key, "")).strip()
    if not value:
        raise ValueError(f"{label} gerekli")
    if len(value) > 1000 or "\r" in value or (key != "team_groups" and "\n" in value):
        raise ValueError(f"{label} geçersiz")
    return value


def _mode(name: str, options: dict) -> str:
    mode = options.get("mode") or MODES[name][0]
    if mode not in MODES[name]:
        raise ValueError("bilinmeyen bağlantı yolu")
    return mode


def _team_groups(text: str) -> dict[str, str]:
    """"Ekip adı = grup DN" satırları -> {grup DN: ekip adı}."""
    found = {}
    for line in filter(None, (line.strip() for line in text.splitlines())):
        team, separator, group = line.partition("=")
        if not separator or not team.strip() or "=" not in group:
            raise ValueError("ekip eşlemesi satırı: Ekip adı = CN=grup,OU=...,DC=...")
        found[group.strip()] = team.strip()
    return found


def _jira(row: Integration, url: str, project: str, options: dict, allowed) -> tuple[str, dict, bool]:
    host = _host(url, allowed)
    if not project.isalnum():
        raise ValueError("proje anahtarı yalnız harf ve rakam olmalı (ör. QA)")
    saved = {"mode": _mode("jira", options)}
    if saved["mode"] == "cloud":
        saved["email"] = _required(options, "email", "e-posta")
    return host, saved, url != row.url or saved != {"mode": "server", **(row.options or {})}


def _smtp(row: Integration, url: str, options: dict, allowed) -> tuple[str, dict, bool]:
    host = _check_host(url.lower(), allowed)
    mode = _mode("smtp", options)
    port = str(options.get("port") or (465 if mode == "ssl" else 587))
    if not port.isdigit() or not 0 < int(port) < 65536:
        raise ValueError("port geçersiz")
    saved = {"mode": mode, "port": port, "sender": _required(options, "sender", "gönderen adresi"),
             "to": _required(options, "to", "alıcılar"), "user": str(options.get("user", "")).strip()[:200]}
    return host, saved, host != row.url or saved["user"] != (row.options or {}).get("user", "")


def _ldap(row: Integration, url: str, options: dict, allowed) -> tuple[str, dict, bool]:
    mode = _mode("ldap", options)
    scheme = "ldap" if mode == "starttls" else "ldaps"
    parts = urlsplit(url)
    if parts.scheme != scheme or not parts.hostname:
        raise ValueError(f"adres {scheme}:// ile başlamalı")
    host = _check_host(parts.hostname.lower(), allowed)
    saved = {"mode": mode, "base_dn": _required(options, "base_dn", "arama kökü (base DN)"),
             "bind_dn": _required(options, "bind_dn", "servis hesabı (bind DN)"),
             "user_filter": str(options.get("user_filter") or "(sAMAccountName={username})").strip()[:300],
             "team_groups": str(options.get("team_groups", "")).strip()[:4000]}
    if "{username}" not in saved["user_filter"]:
        raise ValueError("kullanıcı süzgecinde {username} olmalı")
    for role in ROLE_GROUPS:
        saved[f"{role}_group"] = str(options.get(f"{role}_group", "")).strip()[:500]
    if not any(saved[f"{role}_group"] for role in ROLE_GROUPS):
        raise ValueError("en az bir rol için grup DN girin")
    _team_groups(saved["team_groups"])
    before = row.options or {}
    return host, saved, url != row.url or saved["bind_dn"] != before.get("bind_dn")


def save(db: Session, vault: Vault, allowed: Sequence[str], actor: str, name: str,
         url: str, project: str, secret: str, options: dict | None = None) -> None:
    """Boş secret kayıtlı anahtarı korur; sunucu veya hesap değişirse yeniden istenir."""
    url, project, secret = url.strip().rstrip("/"), project.strip(), secret.strip()
    options = options or {}
    row = db.get(Integration, name) or Integration(name=name, url="", project="")
    if name == "teams":  # adresin tamamı gizlidir, ekranda yalnız sunucu adı görünür
        host = _host(secret, allowed) if secret else row.url
        row.url = host
    else:
        if name == "jira":
            host, saved, changed = _jira(row, url, project, options, allowed)
            row.project = project
        else:
            host, saved, changed = {"smtp": _smtp, "ldap": _ldap}[name](row, url, options, allowed)
        if changed:  # kayıtlı parola başka sunucuya veya hesaba gönderilmez
            row.secret = None
        row.url, row.options = url, saved
    if secret:
        register_secret(secret)
        row.secret = vault.encrypt(secret)
    if not row.secret and not (name == "smtp" and not row.options.get("user")):
        raise ValueError("anahtar girilmedi")
    db.add(row)
    audit.record(db, actor, "integration.saved", name=name, host=host, key_changed=bool(secret))


def delete(db: Session, actor: str, name: str) -> None:
    if row := db.get(Integration, name):
        db.delete(row)
        audit.record(db, actor, "integration.deleted", name=name)


def status(db: Session) -> dict:
    """Ekrana giden bilgi; anahtarın kendisi hiç dönmez."""
    rows = {name: db.get(Integration, name) for name in NAMES}
    return {name: {"url": row.url, "project": row.project, "options": row.options or {},
                   "has_secret": bool(row.secret)} if row else None for name, row in rows.items()}


def _secret(row: Integration, vault: Vault) -> str:
    secret = vault.decrypt(row.secret) if row.secret else ""
    if secret:
        register_secret(secret)
    return secret


def _load(db: Session, vault: Vault, allowed: Sequence[str], name: str) -> tuple[str, str, str, dict] | None:
    """(adres, proje, anahtar, ek alanlar). Kayıt yoksa None; sunucu artık izinli değilse ValueError."""
    row = db.get(Integration, name)
    if not row:
        return None
    secret, options = _secret(row, vault), row.options or {}
    url = secret if name == "teams" else row.url
    if name == "smtp":
        _check_host(url.lower(), allowed)
    elif name == "ldap":
        _check_host((urlsplit(url).hostname or "").lower(), allowed)
    else:
        _host(url, allowed)
    return url, row.project, secret, options


def smtp_settings(found: tuple[str, str, str, dict]) -> NotifySettings:
    host, _, password, options = found
    ssl_mode = options["mode"] == "ssl"
    return NotifySettings(host=host, port=int(options["port"]), sender=options["sender"],
                          to=tuple(a.strip() for a in options["to"].split(",") if a.strip()),
                          user=options.get("user", ""), starttls=not ssl_mode, ssl=ssl_mode, password=password)


def ldap_settings(found: tuple[str, str, str, dict]) -> DirectorySettings:
    url, _, password, options = found
    return DirectorySettings(
        url=url, base_dn=options["base_dn"], bind_dn=options["bind_dn"], bind_password=password,
        user_filter=options["user_filter"],
        group_roles={options[f"{role}_group"]: role for role in ROLE_GROUPS if options.get(f"{role}_group")},
        group_teams=_team_groups(options.get("team_groups", "")), start_tls=options["mode"] == "starttls")


def jira_report(event, http: httpx.Client, project: str, cloud: bool = False) -> str | None:
    """Açılan kaydın anahtarı; kayıt gerekmiyorsa None. 'error' (ortam sorunu) kayıt açmaz.

    Aynı senaryonun açık kaydı varsa yenisi açılmaz. Kayda yalnız senaryo adı ve koşum numarası yazılır.
    """
    if event.status != "failed":
        return None
    label = "ainan-" + hashlib.sha256(event.test.encode()).hexdigest()[:16]
    jql = f'project = "{project}" AND labels = "{label}" AND statusCategory != Done'
    search = "/rest/api/3/search/jql" if cloud else "/rest/api/2/search"  # Cloud eski aramayı kaldırdı
    found = http.get(search, params={"jql": jql, "maxResults": 1, "fields": "key"})
    if found.raise_for_status().json()["issues"]:
        return None
    reply = http.post("/rest/api/2/issue", json={"fields": {
        "project": {"key": project}, "issuetype": {"name": "Bug"}, "labels": [label],
        "summary": f"Otomasyon testi kaldı: {event.test}"[:250],
        "description": f"Ainan koşum numarası: {event.run_id}"}})
    return reply.raise_for_status().json()["key"]


def _jira_client(url: str, token: str, options: dict) -> httpx.Client:
    """Server / Data Center: kişisel erişim anahtarı. Cloud: e-posta + API anahtarı."""
    if options.get("mode") == "cloud":
        return httpx.Client(base_url=url, auth=(options["email"], token), timeout=10)
    return httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=10)


def check(db: Session, vault: Vault, allowed: Sequence[str], name: str) -> None:
    """Kayıtlı bağlantıyı dener. Teams'e kısa bir deneme mesajı gider; e-posta gönderilmez."""
    found = _load(db, vault, allowed, name)
    if not found:
        raise ValueError("önce kaydedin")
    url, _, secret, options = found
    try:
        if name == "jira":
            with _jira_client(url, secret, options) as http:
                http.get("/rest/api/2/myself").raise_for_status()
        elif name == "teams":
            httpx.post(url, json={"text": "Ainan bağlantı denemesi"}, timeout=10).raise_for_status()
        elif name == "smtp":
            with smtp_connection(smtp_settings(found)) as server:
                server.noop()
        else:
            settings = ldap_settings(found)
            if not directory._connect(settings)(settings.bind_dn, settings.bind_password):
                raise ValueError("servis hesabı veya parolası kabul edilmedi")
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"sunucu isteği reddetti (HTTP {exc.response.status_code})") from None
    except smtplib.SMTPAuthenticationError:
        raise ValueError("e-posta sunucusu kullanıcı adı veya parolayı kabul etmedi") from None
    except (httpx.HTTPError, smtplib.SMTPException, LDAPException, DirectoryUnavailable, OSError) as exc:
        raise ValueError(f"sunucuya ulaşılamadı ({type(exc).__name__})") from None


def apply_saved(sessions: sessionmaker, config: Config, vault: Vault) -> Config:
    """Arayüzden kaydedilenleri (izinli sunucular, e-posta, LDAP) çalışan ayara bağlar."""
    if config.allowlist_editable and not isinstance(config.policy, LivePolicy):
        config = replace(config, policy=LivePolicy(config.policy, allowlist.reader(sessions, "test")),
                         extra_integration_hosts=allowlist.reader(sessions, "integration"))

    def saved(name: str, build):
        def read():
            try:
                with sessions() as db:
                    found = _load(db, vault, current.hosts_for_integrations(), name)
                return build(found) if found else None
            except Exception as exc:  # bozuk kayıt girişi ve koşumu durdurmasın
                log.warning("integration_failed", extra={"data": {"name": name, "type": type(exc).__name__}})
                return None
        return read

    current = replace(config, saved_smtp=saved("smtp", smtp_settings), saved_ldap=saved("ldap", ldap_settings))
    return current


def connect_events(sessions: sessionmaker, config: Config, vault: Vault, registry: Registry) -> Config:
    """Kayıtlı bağlantıları koşum olaylarına bağlar; güncel ayarı döner."""
    config = apply_saved(sessions, config, vault)

    def saved(name: str):
        with sessions.begin() as db:
            return _load(db, vault, config.hosts_for_integrations(), name)

    def open_issue(event) -> None:
        try:
            if event.status == "failed" and (found := saved("jira")):
                url, project, token, options = found
                with _jira_client(url, token, options) as http:
                    jira_report(event, http, project, options.get("mode") == "cloud")
        except Exception as exc:  # hata metninde adres veya anahtar olabilir; yalnız türü yazılır
            log.warning("integration_failed", extra={"data": {"name": "jira", "type": type(exc).__name__}})

    registry.on_run_finished(open_issue)
    return replace(config, teams_webhook=lambda: (saved("teams") or (None,))[0])

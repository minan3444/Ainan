"""Uygulamadan bağlanan dış sistemler: Jira (kalan koşuma kayıt) ve Teams (toplu koşum bildirimi).

Anahtarlar şifreli saklanır, geri okunmaz, loga yazılmaz. İstek yalnız
config/tap.yaml -> integration_hosts listesindeki sunuculara gider.
"""
import hashlib
from collections.abc import Sequence
from dataclasses import replace
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app.adapters import audit
from app.adapters.db import Integration
from app.adapters.files import Config
from app.adapters.logs import log, register_secret
from app.adapters.vault import Vault
from tap_sdk import Registry

NAMES = ("jira", "teams")
LOCAL = ("localhost", "127.0.0.1")


def _host(url: str, allowed: Sequence[str]) -> str:
    """İzinli ve güvenli adresin sunucu adı; değilse ValueError (adres hata metnine yazılmaz)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" and not (parts.scheme == "http" and host in LOCAL):
        raise ValueError("adres https olmalı")
    if parts.username or parts.password:
        raise ValueError("adresin içine kullanıcı adı veya parola yazılmaz")
    if host not in [item.lower() for item in allowed]:
        raise ValueError(f"bu sunucu izinli değil: {host} (config/tap.yaml: integration_hosts)")
    return host


def save(db: Session, vault: Vault, allowed: Sequence[str], actor: str, name: str,
         url: str, project: str, secret: str) -> None:
    """Boş secret kayıtlı anahtarı korur; adres değişirse anahtar yeniden istenir."""
    url, project, secret = url.strip().rstrip("/"), project.strip(), secret.strip()
    row = db.get(Integration, name) or Integration(name=name, url="", project="")
    if name == "jira":
        host = _host(url, allowed)
        if not project.isalnum():
            raise ValueError("proje anahtarı yalnız harf ve rakam olmalı (ör. QA)")
        if url != row.url:
            row.secret = None
        row.url, row.project = url, project
    else:  # teams: adresin tamamı gizlidir, ekranda yalnız sunucu adı görünür
        host = _host(secret, allowed) if secret else row.url
        row.url = host
    if secret:
        register_secret(secret)
        row.secret = vault.encrypt(secret)
    if not row.secret:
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
    return {name: {"url": row.url, "project": row.project} if row else None for name, row in rows.items()}


def _load(db: Session, vault: Vault, allowed: Sequence[str], name: str) -> tuple[str, str, str] | None:
    """(adres, proje, anahtar). Kayıt yoksa None; sunucu artık izinli değilse ValueError."""
    row = db.get(Integration, name)
    if not row:
        return None
    secret = vault.decrypt(row.secret)
    register_secret(secret)
    url = row.url if name == "jira" else secret
    _host(url, allowed)
    return url, row.project, secret


def jira_report(event, http: httpx.Client, project: str) -> str | None:
    """Açılan kaydın anahtarı; kayıt gerekmiyorsa None. 'error' (ortam sorunu) kayıt açmaz.

    Aynı senaryonun açık kaydı varsa yenisi açılmaz. Kayda yalnız senaryo adı ve koşum numarası yazılır.
    """
    if event.status != "failed":
        return None
    label = "ainan-" + hashlib.sha256(event.test.encode()).hexdigest()[:16]
    jql = f'project = "{project}" AND labels = "{label}" AND statusCategory != Done'
    found = http.get("/rest/api/2/search", params={"jql": jql, "maxResults": 1, "fields": "key"})
    if found.raise_for_status().json()["issues"]:
        return None
    reply = http.post("/rest/api/2/issue", json={"fields": {
        "project": {"key": project}, "issuetype": {"name": "Bug"}, "labels": [label],
        "summary": f"Otomasyon testi kaldı: {event.test}"[:250],
        "description": f"Ainan koşum numarası: {event.run_id}"}})
    return reply.raise_for_status().json()["key"]


def _jira_client(url: str, token: str) -> httpx.Client:
    return httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=10)


def check(db: Session, vault: Vault, allowed: Sequence[str], name: str) -> None:
    """Kayıtlı bağlantıyı dener. Teams'e kısa bir deneme mesajı gider."""
    found = _load(db, vault, allowed, name)
    if not found:
        raise ValueError("önce kaydedin")
    url, _, secret = found
    try:
        if name == "jira":
            with _jira_client(url, secret) as http:
                http.get("/rest/api/2/myself").raise_for_status()
        else:
            httpx.post(url, json={"text": "Ainan bağlantı denemesi"}, timeout=10).raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"sunucu isteği reddetti (HTTP {exc.response.status_code})") from None
    except httpx.HTTPError as exc:
        raise ValueError(f"sunucuya ulaşılamadı ({type(exc).__name__})") from None


def connect_events(sessions: sessionmaker, config: Config, vault: Vault, registry: Registry) -> Config:
    """Kayıtlı bağlantıları koşum olaylarına bağlar; Teams adresini okuyabilen ayarı döner."""
    def saved(name: str):
        with sessions.begin() as db:
            return _load(db, vault, config.integration_hosts, name)

    def open_issue(event) -> None:
        try:
            if event.status == "failed" and (found := saved("jira")):
                url, project, token = found
                with _jira_client(url, token) as http:
                    jira_report(event, http, project)
        except Exception as exc:  # hata metninde adres veya anahtar olabilir; yalnız türü yazılır
            log.warning("integration_failed", extra={"data": {"name": "jira", "type": type(exc).__name__}})

    registry.on_run_finished(open_issue)
    return replace(config, teams_webhook=lambda: (saved("teams") or (None,))[0])

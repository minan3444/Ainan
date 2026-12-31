"""Set / plan koşumu bitince kalanları Teams (webhook) veya e-postayla bildirir.

Mesajda yalnız test adları ve sayılar vardır; adım, değer veya ekran görüntüsü gönderilmez.
Gönderim hatası koşumu etkilemez, loga yazılır.
"""
import os
import smtplib
from contextlib import contextmanager
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from app.adapters.persistence.db import Batch, Run, now
from app.adapters.ops.config import Config
from app.adapters.connectors.notify_settings import NotifySettings
from app.adapters.ops.logs import log

LISTED = 20


def summary(db, batch: Batch) -> tuple[str, str] | None:
    """(konu, metin). Her şey geçtiyse None."""
    runs = list(db.scalars(select(Run).where(Run.batch_id == batch.id)))
    failed = [r for r in runs if r.status not in ("passed", "cancelled")]
    cancelled = sum(r.status == "cancelled" for r in runs)
    skipped = batch.skipped or []
    if not failed and not skipped and not cancelled:
        return None
    subject = f"Ainan: {batch.title} — {len(failed)} kaldı, {len(skipped)} atlandı" + (f", {cancelled} iptal" if cancelled else "")
    lines = [subject, f"Toplam {len(runs)} koşum, {len(runs) - len(failed) - cancelled} geçti."]
    lines += [f"✗ {r.version.test.name}" for r in failed[:LISTED]]
    if len(failed) > LISTED:
        lines.append(f"… ve {len(failed) - LISTED} koşum daha")
    return subject, "\n".join(lines)


def batch_finished(db: sessionmaker, config: Config, batch_id: str | None) -> None:
    """Gruptaki son koşum bitince bir kez gönderir."""
    if not (config.notify or config.teams_webhook or config.saved_smtp) or not batch_id:
        return
    try:
        teams = config.teams_webhook() if config.teams_webhook else None
        if not (config.current_notify() or teams):
            return
        with db.begin() as session:
            open_runs = session.scalar(select(Run.id).where(
                Run.batch_id == batch_id, Run.status.in_(("queued", "running", "cancelling"))).limit(1))
            if open_runs:
                return
            claimed = session.execute(update(Batch).where(
                Batch.id == batch_id, Batch.notified_at.is_(None)).values(notified_at=now()))
            batch = session.get(Batch, batch_id)
            message = claimed.rowcount and batch and summary(session, batch)
        if message:
            send(config, *message, teams=teams)
    except Exception as exc:  # bildirim koşumu bozmamalı; adres loga yazılmasın
        log.warning("notify_failed", extra={"data": {"batch": batch_id, "type": type(exc).__name__}})


@contextmanager
def smtp_connection(settings: NotifySettings):
    """Şifreli (seçime göre baştan TLS veya STARTTLS) ve gerekiyorsa oturum açılmış bağlantı."""
    context = ssl.create_default_context()
    server = (smtplib.SMTP_SSL(settings.host, settings.port, timeout=10, context=context) if settings.ssl
              else smtplib.SMTP(settings.host, settings.port, timeout=10))
    with server:
        if settings.starttls and not settings.ssl:
            server.starttls(context=context)
        if settings.user:
            server.login(settings.user, settings.password or os.environ.get("TAP_SMTP_PASSWORD", ""))
        yield server


def send(config: Config, subject: str, text: str, teams: str | None = None) -> None:
    """teams: Entegrasyonlar sayfasında kayıtlı adres; dosyadaki bildirim ayarına ek olarak kullanılır."""
    settings = config.current_notify()
    urls = [teams] if teams else []
    if settings and settings.webhook:
        url = os.environ.get("TAP_NOTIFY_WEBHOOK", "")
        parts = urlsplit(url)
        if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("TAP_NOTIFY_WEBHOOK https olmalı")
        urls.append(url)
    for url in dict.fromkeys(urls):
        context = ssl.create_default_context()  # işletim sistemi sertifika deposu
        httpx.post(url, json={"text": text}, timeout=10, verify=context).raise_for_status()
    if settings and settings.host:
        mail = EmailMessage()
        mail["Subject"], mail["From"], mail["To"] = subject, settings.sender, ", ".join(settings.to)
        mail.set_content(text)
        with smtp_connection(settings) as server:
            server.send_message(mail)

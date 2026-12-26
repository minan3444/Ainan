"""Bildirim ayarı (config/tap.yaml notify). Adres ve parola .env veya ortam değişkeninden gelir."""
from dataclasses import dataclass


@dataclass(frozen=True)
class NotifySettings:
    webhook: bool = False
    host: str = ""
    port: int = 587
    sender: str = ""
    to: tuple[str, ...] = ()
    user: str = ""
    starttls: bool = True
    ssl: bool = False  # bağlantı baştan TLS (465)
    password: str = ""  # arayüzden kaydedildiyse; yoksa TAP_SMTP_PASSWORD


def parse(data: dict) -> NotifySettings | None:
    smtp = data.get("smtp") or {}
    settings = NotifySettings(
        webhook=bool(data.get("webhook")), host=str(smtp.get("host") or ""),
        port=int(smtp.get("port") or 587), sender=str(smtp.get("sender") or ""),
        to=tuple(smtp.get("to") or ()), user=str(smtp.get("user") or ""),
        starttls=smtp.get("starttls", True) is not False)
    if settings.host and not (settings.sender and settings.to):
        raise ValueError("notify.smtp: sender ve to gerekli")
    if settings.user and not settings.starttls:
        raise ValueError("notify.smtp: parola şifresiz bağlantıda gönderilmez (starttls açık olmalı)")
    return settings if settings.webhook or settings.host else None

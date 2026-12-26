"""Yapısal loglama: her satır bir JSON kaydı (logs/tap.jsonl).

Kullanım:  log.info("run_finished", extra={"data": {"passed": True}})
Mesaj sabit bir olay adıdır; değişken bilgiler "data" içinde durur.
"""
import json
import logging
import re
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

log = logging.getLogger("tap")
run_id: ContextVar[str | None] = ContextVar("run_id", default=None)

_secrets: set[str] = set()
_SENSITIVE_KEY = re.compile(r"password|secret|token|authorization|cookie", re.I)


def register_secret(value: str) -> None:
    """Bu değer bundan sonra hiçbir log satırında görünmez."""
    if value:
        _secrets.add(value)


def redact(text: str) -> str:
    for secret in sorted(_secrets, key=len, reverse=True):
        text = text.replace(secret, "***")
    return text


def _clean(value):
    if isinstance(value, dict):
        return {k: "***" if _SENSITIVE_KEY.search(str(k)) else _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return redact(value) if isinstance(value, str) else value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "event": redact(record.getMessage()),
            "run_id": run_id.get(),
            **_clean(getattr(record, "data", {})),
        }
        if record.exc_info:
            entry["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(folder: Path, level: str = "INFO") -> None:
    for handler in list(log.handlers):
        log.removeHandler(handler)
        handler.close()
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / "tap.jsonl", maxBytes=5_000_000, backupCount=10,
                                  encoding="utf-8")
    handler.setFormatter(JsonFormatter())
    log.addHandler(handler)
    log.setLevel(level)
    log.propagate = False

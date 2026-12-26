"""İmzalı lisans dosyası (Ed25519). Kurulu makinede yalnız AÇIK anahtar bulunur.

Not: kaynak kodu müşteride olan bir üründe lisans denetimi kasıtlı değişikliği engelleyemez;
sözleşmenin teknik karşılığıdır.
"""
import base64
import json
from datetime import date
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.domain.features import FEATURES, PACKAGES


def _content(data: dict) -> bytes:
    return json.dumps({k: v for k, v in data.items() if k != "signature"},
                      sort_keys=True, ensure_ascii=False).encode()


def keygen(folder: Path) -> str:
    """Satıcı tarafı: özel anahtarı dosyaya yazar, ayara girecek açık anahtarı döner."""
    target = folder / "license-private.key"
    if target.exists():
        raise ValueError(f"{target} zaten var")
    key = Ed25519PrivateKey.generate()
    folder.mkdir(parents=True, exist_ok=True)
    target.write_bytes(base64.b64encode(key.private_bytes_raw()))
    return base64.b64encode(key.public_key().public_bytes_raw()).decode()


def sign(private_key: Path, customer: str, package: str, expires: str) -> str:
    if package not in PACKAGES:
        raise ValueError(f"paket şunlardan biri olmalı: {', '.join(PACKAGES)}")
    date.fromisoformat(expires)
    data = {"customer": customer, "package": package, "features": list(PACKAGES[package]), "expires": expires}
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key.read_bytes()))
    data["signature"] = base64.b64encode(key.sign(_content(data))).decode()
    return json.dumps(data, ensure_ascii=False, indent=2)


def read(file: Path, public_key: str, today: date | None = None) -> dict:
    """Geçerli lisans içeriği; değilse ValueError."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key))
        key.verify(base64.b64decode(data["signature"]), _content(data))
        expires = date.fromisoformat(data["expires"])
    except FileNotFoundError:
        raise ValueError("lisans dosyası yok") from None
    except (InvalidSignature, KeyError, TypeError, ValueError):
        raise ValueError("lisans dosyası geçersiz veya değiştirilmiş") from None
    if expires < (today or date.today()):
        raise ValueError("lisansın süresi dolmuş")
    return data


def enabled(disabled: list, file: Path | None, public_key: str) -> frozenset[str]:
    """Açık anahtar tanımlı değilse lisans aranmaz; tanımlıysa yalnız lisanstakiler açılır.
    Geçersiz lisansta seçmeli özellikler kapanır, temel ürün çalışmaya devam eder."""
    allowed = set(FEATURES)
    if public_key:
        try:
            allowed &= set(read(file, public_key)["features"]) if file else set()
        except ValueError:
            allowed = set()
    return frozenset(allowed - set(disabled))

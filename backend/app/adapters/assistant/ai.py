"""AI ayarları: kaydetme ve seçili sağlayıcıyı hazırlama."""
from collections.abc import Sequence
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from app.adapters.access import audit
from app.adapters.persistence.db import LlmSettings
from app.adapters.assistant.llm import PROVIDERS, LLMError, LLMProvider
from app.adapters.ops.logs import register_secret
from app.adapters.access.vault import Vault


def save_settings(db: Session, vault: Vault, allowed_urls: Sequence[str], actor: str,
                  provider: str, model: str, base_url: str, api_key: str, vision: bool = False,
                  full_page: bool = False) -> None:
    """Boş api_key kayıtlı anahtarı korur; sağlayıcı veya adres değişirse anahtar silinir."""
    base_url = base_url.strip().rstrip("/")
    if provider not in PROVIDERS:
        raise ValueError("bilinmeyen sağlayıcı")
    if base_url not in [url.rstrip("/") for url in allowed_urls]:
        raise ValueError("bu adres izinli değil (config/tap.yaml: llm_allowed_urls)")
    parts = urlsplit(base_url)
    if parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1"):
        raise ValueError("adres https olmalı (yalnız bu bilgisayardaki model için http olabilir)")
    settings = db.get(LlmSettings, 1) or LlmSettings(id=1)
    if (settings.provider, settings.base_url) != (provider, base_url):
        settings.api_key = None
    settings.provider, settings.model, settings.base_url = provider, model.strip(), base_url
    settings.vision, settings.full_page = vision, full_page
    if api_key.strip():
        register_secret(api_key.strip())
        settings.api_key = vault.encrypt(api_key.strip())
    db.add(settings)
    audit.record(db, actor, "ai.settings_saved", provider=provider, model=settings.model,
                 base_url=base_url, key_changed=bool(api_key.strip()), vision=vision,
                 full_page=full_page)


def load_provider(db: Session, vault: Vault, allowed_urls: Sequence[str],
                  ca_file: str | None = None) -> LLMProvider:
    settings = db.get(LlmSettings, 1)
    if not settings:
        raise LLMError("yapay zekâ ayarlanmamış (Entegrasyonlar sayfası)")
    if settings.base_url not in [url.rstrip("/") for url in allowed_urls]:
        raise LLMError("kayıtlı sağlayıcı adresi artık izinli değil")
    key = vault.decrypt(settings.api_key) if settings.api_key else ""
    if not key and settings.provider != "openai_compatible":
        raise LLMError("API anahtarı girilmemiş (Entegrasyonlar sayfası)")
    register_secret(key)
    return PROVIDERS[settings.provider](settings.model, key, settings.base_url, ca_file,
                                        vision=bool(settings.vision), full_page=bool(settings.full_page))

"""Yapay zekâ sağlayıcı ayarı (yalnız yönetici)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import sessionmaker

from app.adapters.access.vault import Vault
from app.adapters.assistant import ai
from app.adapters.ops.config import Config
from app.adapters.persistence.db import LlmSettings, User


class AiSettings(BaseModel):
    provider: str = Field(max_length=32)
    model: str = Field(min_length=1, max_length=100, pattern=r"^[\w.:\-]+$")
    base_url: str = Field(max_length=200)
    api_key: str = Field(default="", max_length=500)
    vision: bool = False
    full_page: bool = False


def provider_loader(db: sessionmaker, config: Config, vault: Vault):
    """Kayıtlı sağlayıcıyı her istekte yeniden okuyan işlev."""
    def provider():
        try:
            with db.begin() as session:
                return ai.load_provider(session, vault, config.llm_allowed_urls, config.llm_ca_file)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    return provider


def router(db: sessionmaker, require, config: Config, vault: Vault, provider) -> APIRouter:
    api = APIRouter()

    @api.get("/api/settings/ai")
    def read_ai_settings(user: User = require("admin")):
        with db.begin() as session:
            s = session.get(LlmSettings, 1)
            current = {"provider": s.provider, "model": s.model, "base_url": s.base_url,
                       "has_key": bool(s.api_key), "vision": bool(s.vision),
                       "full_page": bool(s.full_page)} if s else None
        return {"current": current, "allowed_urls": config.llm_allowed_urls}

    @api.put("/api/settings/ai")
    def write_ai_settings(body: AiSettings, user: User = require("admin")):
        try:
            with db.begin() as session:
                ai.save_settings(session, vault, config.llm_allowed_urls, user.username,
                                 **body.model_dump())
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    @api.post("/api/settings/ai/test")
    def test_ai(user: User = require("admin")):
        provider().complete("Kısa cevap ver.", "Yalnızca TAMAM yaz.")
        return {"ok": True}

    return api

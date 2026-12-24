"""LLM sağlayıcıları. İş kodu yalnızca `complete(system, user) -> str` bilir."""
from dataclasses import dataclass
from typing import Protocol

import anthropic
import httpx

TIMEOUT_SECONDS = 90
MAX_TOKENS = 16_000
# Güvenlik reddinde sunucu tarafı yedek modeli destekleyen Claude modelleri
_FALLBACK_MODELS = {"claude-opus-5-6", "claude-opus-5-5", "claude-sonnet-5-6", "claude-fable-5-2"}


class LLMError(Exception):
    """Kullanıcıya gösterilebilir hata; anahtar veya istek içeriği taşımaz."""


class LLMProvider(Protocol):
    def complete(self, system: str, user: str) -> str: ...


def _http_error(status: int) -> LLMError:
    reasons = {400: "istek reddedildi (model adını kontrol edin)", 401: "API anahtarı geçersiz",
               403: "API anahtarının yetkisi yok", 404: "model veya adres bulunamadı",
               429: "kota veya hız sınırı aşıldı"}
    return LLMError(f"{reasons.get(status, 'sağlayıcı hatası')} (HTTP {status})")


@dataclass
class Claude:
    model: str
    api_key: str
    base_url: str
    http: httpx.Client | None = None

    def complete(self, system: str, user: str) -> str:
        client = anthropic.Anthropic(api_key=self.api_key, base_url=self.base_url,
                                     timeout=TIMEOUT_SECONDS, http_client=self.http)
        request = dict(model=self.model, max_tokens=MAX_TOKENS, system=system,
                       messages=[{"role": "user", "content": user}])
        try:
            if self.model in _FALLBACK_MODELS:
                response = client.beta.messages.create(
                    **request, betas=["server-side-fallback-2026-07-01"],
                    extra_body={"fallbacks": "default"})
            else:
                response = client.messages.create(**request)
        except anthropic.APIStatusError as exc:
            raise _http_error(exc.status_code) from None
        except anthropic.APIConnectionError:
            raise LLMError("sağlayıcıya bağlanılamadı") from None
        if response.stop_reason != "end_turn":
            raise LLMError(f"model yanıtı tamamlamadı ({response.stop_reason})")
        return "".join(block.text for block in response.content if block.type == "text")


@dataclass
class _Rest:
    """Ortak HTTP çağrısı: yönlendirme izlenmez, böylece anahtar başka adrese gitmez."""
    model: str
    api_key: str
    base_url: str
    http: httpx.Client | None = None

    def _post(self, path: str, headers: dict, body: dict) -> dict:
        client = self.http or httpx.Client(timeout=TIMEOUT_SECONDS)
        try:
            response = client.post(self.base_url.rstrip("/") + path, headers=headers, json=body)
        except httpx.HTTPError:
            raise LLMError("sağlayıcıya bağlanılamadı") from None
        if response.status_code != 200:
            raise _http_error(response.status_code)
        return response.json()


class Gemini(_Rest):
    def complete(self, system: str, user: str) -> str:
        data = self._post(f"/v1beta/models/{self.model}:generateContent",
                          {"x-goog-api-key": self.api_key},
                          {"systemInstruction": {"parts": [{"text": system}]},
                           "contents": [{"role": "user", "parts": [{"text": user}]}]})
        try:
            candidate = data["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise LLMError(f"model yanıtı tamamlamadı ({candidate.get('finishReason')})")
            return "".join(part.get("text", "") for part in candidate["content"]["parts"])
        except (KeyError, IndexError):
            raise LLMError("sağlayıcıdan beklenmeyen yanıt") from None


class OpenAICompatible(_Rest):
    """Ollama, vLLM ve kurum içi modeller."""

    def complete(self, system: str, user: str) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = self._post("/chat/completions", headers, {
            "model": self.model, "messages": [{"role": "system", "content": system},
                                              {"role": "user", "content": user}]})
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("sağlayıcıdan beklenmeyen yanıt") from None


PROVIDERS = {"anthropic": Claude, "gemini": Gemini, "openai_compatible": OpenAICompatible}

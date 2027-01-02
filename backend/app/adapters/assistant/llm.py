"""LLM sağlayıcıları. İş kodu yalnızca `complete(system, user, image=None) -> str` bilir."""
import base64
import functools
import re
import ssl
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


OFFICIAL_CLAUDE = "https://api.anthropic.com"
UNREACHABLE = "sağlayıcıya bağlanılamadı (adres, ağ/proxy veya sertifika)"
TIMED_OUT = (f"sağlayıcı {TIMEOUT_SECONDS} saniyede yanıt vermedi; yeniden deneyin "
             "veya daha hızlı bir model seçin")


def tls_context(ca_file: str | None = None) -> ssl.SSLContext:
    """İşletim sistemi sertifika deposu (kurum kök sertifikası dahil) + isteğe bağlı dosya."""
    context = ssl.create_default_context()
    if ca_file:
        try:
            context.load_verify_locations(ca_file)
        except OSError:
            raise LLMError("kurum sertifika dosyası okunamadı (llm_ca_file)") from None
    return context


class LLMProvider(Protocol):
    def complete(self, system: str, user: str, image: bytes | None = None) -> str: ...  # image: PNG


# 10 ve daha fazla rakam: kimlik, kart, hesap, telefon. Aradaki boşluk, nokta, tire, eğik çizgi, parantez
# sayılmaz. İlk seçenek tarihtir (saatiyle); o olduğu gibi gider.
LONG_NUMBER = re.compile(
    r"(?<!\d)(?:(?P<date>(?:\d{4}-\d\d-\d\d|\d\d\.\d\d\.\d{4})(?:[ T]\d\d:\d\d(?::\d\d)?)?)(?!\d)"
    r"|\d(?:[ \xa0\t.()/\u2013-]{0,3}\d){9,}(?!\d))")
PLACEHOLDER = re.compile(r"(?i)XGIZLI(\d+)X")  # sayfalardaki öğe adlarında geçmeyecek bir yazı


def hide_numbers(complete):
    """Uzun numaralar sağlayıcıya gitmez: yer tutucu gönderilir, yanıtta yerine konur.
    Görüntü parçasındaki rakamlar gizlenemez."""
    @functools.wraps(complete)
    def safe(self, system: str, user: str, image: bytes | None = None) -> str:
        hidden: list[str] = []

        def mask(found: re.Match) -> str:
            if found["date"]:
                return found[0]
            if found[0] not in hidden:
                hidden.append(found[0])
            return f"XGIZLI{hidden.index(found[0]) + 1}X"

        def unmask(found: re.Match) -> str:
            number = int(found[1])
            return hidden[number - 1] if 0 < number <= len(hidden) else found[0]

        masked = LONG_NUMBER.sub(mask, user)
        if hidden:
            system += "\nXGIZLI1X gibi yazılar gizlenmiş değerlerdir; gerektiğinde harfi harfine kopyala."
        answer = PLACEHOLDER.sub(unmask, complete(self, system, masked, image))
        # bozulmuş yer tutucu kaydedilecek teste değer diye yazılmasın
        if hidden and re.search(r"(?i)gizli\\?[ _-]?\d", answer):
            raise LLMError("model gizlenen numarayı bozdu; yeniden deneyin")
        return answer
    return safe


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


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
    ca_file: str | None = None
    http: httpx.Client | None = None
    vision: bool = False  # görüntü parçası gönderilebilir mi (yönetici ayarı)
    full_page: bool = False  # adımlardan sonraki sayfanın tüm metni gönderilsin mi (yönetici ayarı)

    @hide_numbers
    def complete(self, system: str, user: str, image: bytes | None = None) -> str:
        content = user if not image else [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64(image)}},
            {"type": "text", "text": user}]
        # yönlendirme izlenmez: x-api-key başka sunucuya taşınmasın
        http = self.http or anthropic.DefaultHttpxClient(
            verify=tls_context(self.ca_file), follow_redirects=False)
        client = anthropic.Anthropic(api_key=self.api_key, base_url=self.base_url,
                                     timeout=TIMEOUT_SECONDS, http_client=http)
        request = dict(model=self.model, max_tokens=MAX_TOKENS, system=system,
                       messages=[{"role": "user", "content": content}])
        try:
            # kurum ağ geçitleri beta alanlarını kabul etmeyebilir
            if self.base_url == OFFICIAL_CLAUDE and self.model in _FALLBACK_MODELS:
                response = client.beta.messages.create(
                    **request, betas=["server-side-fallback-2026-07-01"],
                    extra_body={"fallbacks": "default"})
            else:
                response = client.messages.create(**request)
        except anthropic.APIStatusError as exc:
            raise _http_error(exc.status_code) from None
        except anthropic.APITimeoutError:
            raise LLMError(TIMED_OUT) from None
        except anthropic.APIConnectionError:
            raise LLMError(UNREACHABLE) from None
        if response.stop_reason != "end_turn":
            raise LLMError(f"model yanıtı tamamlamadı ({response.stop_reason})")
        return "".join(block.text for block in response.content if block.type == "text")


@dataclass
class _Rest:
    """Ortak HTTP çağrısı: yönlendirme izlenmez, böylece anahtar başka adrese gitmez."""
    model: str
    api_key: str
    base_url: str
    ca_file: str | None = None
    http: httpx.Client | None = None
    vision: bool = False  # görüntü parçası gönderilebilir mi (yönetici ayarı)
    full_page: bool = False  # adımlardan sonraki sayfanın tüm metni gönderilsin mi (yönetici ayarı)

    def _post(self, path: str, headers: dict, body: dict) -> dict:
        client = self.http or httpx.Client(timeout=TIMEOUT_SECONDS,
                                           verify=tls_context(self.ca_file))
        try:
            response = client.post(self.base_url.rstrip("/") + path, headers=headers, json=body)
        except httpx.ConnectTimeout:
            raise LLMError(UNREACHABLE) from None
        except httpx.TimeoutException:
            raise LLMError(TIMED_OUT) from None
        except httpx.HTTPError:
            raise LLMError(UNREACHABLE) from None
        if response.status_code != 200:
            raise _http_error(response.status_code)
        return response.json()


class Gemini(_Rest):
    @hide_numbers
    def complete(self, system: str, user: str, image: bytes | None = None) -> str:
        parts = [{"text": user}]
        if image:
            parts.append({"inlineData": {"mimeType": "image/png", "data": _b64(image)}})
        data = self._post(f"/v1beta/models/{self.model}:generateContent",
                          {"x-goog-api-key": self.api_key},
                          {"systemInstruction": {"parts": [{"text": system}]},
                           "contents": [{"role": "user", "parts": parts}]})
        try:
            candidate = data["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise LLMError(f"model yanıtı tamamlamadı ({candidate.get('finishReason')})")
            return "".join(part.get("text", "") for part in candidate["content"]["parts"])
        except (KeyError, IndexError):
            raise LLMError("sağlayıcıdan beklenmeyen yanıt") from None


class OpenAICompatible(_Rest):
    """Qwen (vLLM, Ollama, DashScope uyumlu mod) ve diğer kurum içi modeller."""

    @hide_numbers
    def complete(self, system: str, user: str, image: bytes | None = None) -> str:
        content = user if not image else [
            {"type": "text", "text": user},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_b64(image)}"}}]
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = self._post("/chat/completions", headers, {
            "model": self.model, "messages": [{"role": "system", "content": system},
                                              {"role": "user", "content": content}]})
        try:
            choice = data["choices"][0]
            if choice.get("finish_reason") not in (None, "stop"):
                raise LLMError(f"model yanıtı tamamlamadı ({choice['finish_reason']})")
            # Qwen gibi modellerin düşünme metni yanıttan ayrılır
            return re.sub(r"(?s)<think>.*?</think>", "", choice["message"]["content"]).strip()
        except (KeyError, IndexError, TypeError):
            raise LLMError("sağlayıcıdan beklenmeyen yanıt") from None


PROVIDERS = {"anthropic": Claude, "gemini": Gemini, "openai_compatible": OpenAICompatible}

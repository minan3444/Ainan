"""Uzun numaralar yapay zekâ sağlayıcısına gitmez; yanıtta yerine konur."""
import json

import httpx
import pytest

from app.adapters.assistant.llm import Gemini, LLMError, OpenAICompatible

SECRETS = ["12345678901", "4111 1111 1111 1111", "0532-123-45-67", "90 (532) 000 11 22", "0532.000.11.22",
           "532 / 000 11 22", "4000.0000.0000.0002", "4000\xa00000\xa00000\xa00002"]
SENTENCE = "; ".join(SECRETS) + f"; tutar 50000, yine {SECRETS[0]}; 2026-12-31 14:00; #telefon_numara_1"


def _answer(provider, text):
    if provider is Gemini:
        return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]}
    return {"choices": [{"finish_reason": "stop", "message": {"content": text}}]}


@pytest.mark.parametrize("provider", [Gemini, OpenAICompatible])
def test_long_numbers_are_hidden_and_restored(provider):
    sent = []

    def handle(request):
        sent.append(request.content.decode("utf-8"))
        return httpx.Response(200, json=_answer(provider, json.dumps([*(f"XGIZLI{i}X" for i in range(1, len(SECRETS) + 1)), "xgizli1x", "telefon_numara_1"])))

    model = provider("m", "k", "http://llm.test", http=httpx.Client(transport=httpx.MockTransport(handle)))
    answer = model.complete("yönerge", SENTENCE)
    body = json.dumps(json.loads(sent[0]), ensure_ascii=False)
    assert not any(secret in body for secret in SECRETS)
    assert "tutar 50000" in body and "yine XGIZLI1X" in body and "2026-12-31 14:00" in body
    assert json.loads(answer) == [*SECRETS, SECRETS[0], "telefon_numara_1"]


@pytest.mark.parametrize("broken", ["XGIZLI9X", "GIZLI 1", "GIZLI_1"])
def test_a_damaged_placeholder_is_not_passed_on(broken):
    def handle(request):
        return httpx.Response(200, json=_answer(OpenAICompatible, broken))

    model = OpenAICompatible("m", "k", "http://llm.test", http=httpx.Client(transport=httpx.MockTransport(handle)))
    with pytest.raises(LLMError, match="yeniden deneyin"):
        model.complete("yönerge", f"kimlik {SECRETS[0]}")


def test_short_numbers_go_as_they_are():
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=_answer(OpenAICompatible, "TAMAM"))

    model = OpenAICompatible("m", "k", "http://llm.test", http=httpx.Client(transport=httpx.MockTransport(handle)))
    assert model.complete("yönerge", "31.12.2026 tarihinde 1.250,00 TL") == "TAMAM"
    system, user = (message["content"] for message in sent[0]["messages"])
    assert (system, user) == ("yönerge", "31.12.2026 tarihinde 1.250,00 TL")

"""Bulunamayan öğe için yeni hedef önerisi. Öneri uygulanmaz; insan onaylar. AI sonucu değiştirmez."""
import json
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field

from app.domain.model import Target
from app.domain.page import on_page

PROMPT_VERSION = "heal_v1"
SYSTEM = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8").strip()
ATTEMPTS = 3  # ilk deneme + en fazla 2 düzeltme


class Proposal(BaseModel):
    target: Target
    confidence: int = Field(ge=0, le=100)
    reason: str = Field(max_length=500)


def propose(complete: Callable[[str, str], str], action: str, old: Target, page: str) -> tuple[Proposal | None, int]:
    """(öneri veya None, deneme sayısı). None: model uygun öğe olmadığını söyledi."""
    request = f"Eylem: {action}\nEski hedef: {old.describe()}\n\n<sayfa>\n{page}\n</sayfa>"
    prompt = request
    for attempt in range(1, ATTEMPTS + 1):
        try:
            reply = complete(SYSTEM, prompt)
            start, end = reply.find("{"), reply.rfind("}")
            if start < 0:
                raise ValueError("yanıtta JSON yok")
            data = json.loads(reply[start:end + 1])
            if data.get("target") is None:
                return None, attempt
            found = Proposal.model_validate(data)
            if not on_page(found.target, page):
                raise ValueError("önerilen öğe sayfa özetinde yok")
            if found.target == old:
                raise ValueError("eski hedefin aynısı önerildi")
            return found, attempt
        except ValueError as exc:
            prompt = f"{request}\n\nÖnceki yanıtın geçersizdi: {str(exc)[:300]}\nDüzeltip yalnız JSON ver."
    raise ValueError("model geçerli bir öneri üretemedi")

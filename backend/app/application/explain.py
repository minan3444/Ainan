"""Kalan koşum için açıklama ve çözüm önerisi. Yalnız öneridir: sonucu veya senaryoyu değiştirmez."""
import json
import re
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field

PROMPT_VERSION = "explain_v1"
SYSTEM = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8").strip()
ATTEMPTS = 3
LIMIT = 6000  # modele giden en fazla karakter
_QUERY = re.compile(r"(https?://[^\s?#'\"]+)[?#][^\s'\"]*")


class Explanation(BaseModel):
    explanation: str = Field(min_length=1, max_length=800)
    suggestion: str = Field(min_length=1, max_length=500)


def facts(cause: str, steps: list[tuple[bool, str, str | None, str | None]], error: str | None) -> str:
    """Gönderilecek bilgi: adımlar (geçti, tanım, hata, konsol/ağ). Adres sorguları atılır;
    girilen değerler koşum sırasında zaten maskelenmiştir. Ekran görüntüsü gönderilmez."""
    lines = [f"Kural önerisi: {cause or '-'}"]
    if error:
        lines.append(f"Koşum hatası: {error}")
    for number, (passed, description, problem, evidence) in enumerate(steps, 1):
        lines.append(f"{number}. {'geçti' if passed else 'KALDI'}: {description}")
        if not passed:
            lines += [f"   hata: {problem}"] + ([f"   konsol/ağ: {evidence}"] if evidence else [])
    text = _QUERY.sub(r"\1", "\n".join(lines))
    return f"<kosum>\n{text[-LIMIT:]}\n</kosum>"


def explain(complete: Callable[[str, str], str], request: str) -> tuple[Explanation, int]:
    prompt = request
    for attempt in range(1, ATTEMPTS + 1):
        try:
            reply = complete(SYSTEM, prompt)
            start, end = reply.find("{"), reply.rfind("}")
            if start < 0:
                raise ValueError("yanıtta JSON yok")
            return Explanation.model_validate(json.loads(reply[start:end + 1])), attempt
        except ValueError as exc:
            prompt = f"{request}\n\nÖnceki yanıtın geçersizdi: {str(exc)[:300]}\nDüzeltip yalnız JSON ver."
    raise ValueError("model geçerli bir açıklama üretemedi")

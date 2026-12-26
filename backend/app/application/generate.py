"""Cümleden test taslağı. Taslak kaydedilmez ve koşulmaz; insan inceleyip kaydeder."""
import json
import re
from collections.abc import Callable
from pathlib import Path

from app.domain.model import TestCase
from app.domain.page import on_page
from app.domain.values import SECRET

ATTEMPTS = 3
# Yönlendirme metni sürümlü dosyadadır; değiştirirken yeni sürüm açıp `tap eval` ile karşılaştırın.
PROMPT_VERSION = "draft_v4"
SYSTEM = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8").strip()
SNAPSHOT_LIMIT = 8000  # bu boyda özet kesilmiş olabilir; o zaman "sayfada yok" denemez
SPLIT_VERSION = "scenarios_v2"
SPLIT = (Path(__file__).parent / "prompts" / f"{SPLIT_VERSION}.txt").read_text(encoding="utf-8").strip()
SCENARIOS = 8
# Bilerek geniş: geçersiz adlı (ör. tireli) uydurma ifadeler de yakalanır.
SECRET_REF = re.compile(r"\{\{\s*secret:[^}]*\}\}")
# bunlardan sonra sayfa bilinmez
CHANGES_PAGE = ("click", "double_click", "right_click", "drag", "check", "uncheck", "press", "select", "back",
                "forward", "reload", "switch_window", "switch_frame", "close_window")
NEEDS_ELEMENT = ("click", "double_click", "right_click", "drag", "check", "uncheck", "scroll_to", "hover",
                 "fill", "select", "press", "upload")


class MissingElement(ValueError):
    """Model istenen öğenin sayfada olmadığını bildirdi; yeniden denenmez."""


def _check_elements(case: TestCase, sentence: str, page: str) -> None:
    """İlk sayfa değişimine kadar, üzerinde işlem yapılan her öğe sayfada olmalı."""
    if not page or len(page) >= SNAPSHOT_LIMIT:
        return
    for step in case.steps:
        if step.action in NEEDS_ELEMENT and not on_page(step.target, page):
            selector = step.target.test_id or step.target.css
            if not (selector and selector in sentence):
                raise ValueError(f"sayfada olmayan öğe: {step.target.describe()}")
        if step.action in CHANGES_PAGE:
            return


def _parse(reply: str, sentence: str, page: str = "") -> TestCase:
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0:
        raise ValueError("yanıtta JSON yok")
    data = json.loads(reply[start:end + 1])
    if isinstance(data, dict) and data.get("missing"):
        raise MissingElement(f"istenen öğe sayfada yok: {str(data['missing'])[:80]}")
    case = TestCase.model_validate(data)
    for step in case.setup + case.steps + case.teardown:
        if step.action == "use":
            raise ValueError("use eylemi kullanılamaz")
        if step.target and step.target.role and not step.target.name:
            raise ValueError("role hedefinde name zorunlu (adsız rol birçok öğeyle eşleşir)")
        if step.action == "goto" and step.url != "{{base_url}}":
            raise ValueError('goto url "{{base_url}}" olmalı')
        match = SECRET.search(step.value or "")
        if match and match[0] not in sentence:
            raise ValueError("kullanıcının istemediği bir sır kullanılamaz")
    _check_elements(case, sentence, page)
    return case


def draft_test(complete: Callable[[str, str], str], sentence: str, page: str) -> TestCase:
    """Geçersiz yanıtta hatayı modele bildirip yeniden dener."""
    request = f"İstek: {sentence}\n\n<sayfa>\n{page}\n</sayfa>"
    prompt = request
    for _ in range(ATTEMPTS):
        try:
            return _parse(complete(SYSTEM, prompt), sentence, page)
        except MissingElement:
            raise
        except ValueError as exc:  # JSON ve şema hataları
            error = str(exc)[:500]
            prompt = f"{request}\n\nÖnceki yanıtın geçersizdi: {error}\nDüzeltip yalnız JSON ver."
    raise ValueError(f"model geçerli bir test üretemedi; isteği daha açık yazın ({error[:200]})")


def split_requirements(complete: Callable[[str, str], str], text: str) -> list[str]:
    """Gereksinim metnini senaryo cümlelerine böler; her cümle ayrıca draft_test'ten geçer."""
    request = f"<metin>\n{text}\n</metin>"
    prompt, error = request, ""
    for _ in range(ATTEMPTS):
        reply = complete(SPLIT, prompt)
        try:
            start, end = reply.find("{"), reply.rfind("}")
            found = json.loads(reply[start:end + 1]).get("scenarios") if start >= 0 else None
            if isinstance(found, list) and (clean := [s.strip()[:2000] for s in found
                                                      if isinstance(s, str) and s.strip()]):
                if all(ref in text for sentence in clean for ref in SECRET_REF.findall(sentence)):
                    return clean[:SCENARIOS]
                error = " Metinde olmayan {{secret:...}} ifadesi kullanma; değerleri metindeki gibi aktar."
        except ValueError:
            pass
        prompt = f"{request}\n\nÖnceki yanıtın geçersizdi. Yalnız istenen JSON'u ver.{error}"
    raise ValueError("metinden senaryo çıkarılamadı")

"""Cümleden test taslağı. Taslak kaydedilmez ve koşulmaz; insan inceleyip kaydeder."""
import json
import re
from collections.abc import Callable
from pathlib import Path

from app.domain.model import TestCase
from app.domain.values import SECRET

ATTEMPTS = 3
# Yönlendirme metni sürümlü dosyadadır; değiştirirken yeni sürüm açıp `tap eval` ile karşılaştırın.
PROMPT_VERSION = "draft_v1"
SYSTEM = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8").strip()
SNAPSHOT_LIMIT = 8000  # bu boyda özet kesilmiş olabilir; o zaman "sayfada yok" denemez
CHANGES_PAGE = ("click", "press", "select", "back")  # bunlardan sonra sayfa bilinmez
NEEDS_ELEMENT = ("click", "hover", "fill", "select", "press", "upload")


def _on_page(target, page: str) -> bool:
    """Hedef, sayfanın erişilebilirlik özetinde var mı (büyük/küçük harf duyarsız, parça eşleşmesi)."""
    lines = [line.strip().lstrip("- ").casefold() for line in page.splitlines()]
    if target.role:
        return any(line.startswith(target.role.casefold()) and target.name.casefold() in line for line in lines)
    if label := target.label:
        return any(label.casefold() in name for line in lines for name in re.findall(r'"([^"]*)"', line))
    if target.text:
        return any(target.text.casefold() in line for line in lines)
    return False  # test_id ve css özetten doğrulanamaz


def _check_elements(case: TestCase, sentence: str, page: str) -> None:
    """İlk sayfa değişimine kadar, üzerinde işlem yapılan her öğe sayfada olmalı."""
    if not page or len(page) >= SNAPSHOT_LIMIT:
        return
    for step in case.steps:
        if step.action in NEEDS_ELEMENT and not _on_page(step.target, page):
            selector = step.target.test_id or step.target.css
            if not (selector and selector in sentence):
                raise ValueError(f"sayfada olmayan öğe: {step.target.describe()}")
        if step.action in CHANGES_PAGE:
            return


def _parse(reply: str, sentence: str, page: str = "") -> TestCase:
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0:
        raise ValueError("yanıtta JSON yok")
    case = TestCase.model_validate(json.loads(reply[start:end + 1]))
    for step in case.steps + case.teardown:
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
        except ValueError as exc:  # JSON ve şema hataları
            error = str(exc)[:500]
            prompt = f"{request}\n\nÖnceki yanıtın geçersizdi: {error}\nDüzeltip yalnız JSON ver."
    raise ValueError(f"model geçerli bir test üretemedi; isteği daha açık yazın ({error[:200]})")

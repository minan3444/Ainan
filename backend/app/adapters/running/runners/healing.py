"""Deterministik yedek bulucu (yapay zekâ yok).

Başarılı koşumda öğenin kimlik bilgileri saklanır. Sonraki koşumda asıl hedef bulunamazsa
bunlar sırayla denenir; yalnız TEK ve görünür eşleşme kabul edilir. Doğrulama (assert) ve
sır yazan adımlar asla iyileştirilmez. Sayfa başlığı değiştiyse iyileştirme yapılmaz.
Saklanan bilgi yalnız yedekten gelen koşumla güncellenmez.
"""
import hashlib
from urllib.parse import urlsplit

from app.domain.model import Step
from app.domain.values import SECRET

# Girilen değerler (value) bilerek okunmaz.
CAPTURE = """el => {
  const tag = el.tagName.toLowerCase(), found = [];
  for (const name of ["data-testid", "id", "name", "placeholder", "aria-label"]) {
    const value = el.getAttribute(name);
    if (value) found.push(`${tag}[${name}=${JSON.stringify(value)}]`);
  }
  if (tag === "button" || tag === "a") {
    const text = (el.innerText || "").trim();
    if (text && text.length < 80) found.push(`${tag}:text-is(${JSON.stringify(text)})`);
  }
  return found;
}"""


def key(step: Step) -> str:
    content = step.action + step.target.model_dump_json(exclude_none=True)
    return hashlib.sha256(content.encode()).hexdigest()


def applies(step: Step) -> bool:
    return step.action in ("click", "fill", "select", "hover") and not step.optional and not SECRET.search(step.value or "")


def page_identity(page) -> str:
    return (page.title() or urlsplit(page.url).path)[:200]


def find(page, saved: dict | None):
    """(locator, kullanılan seçici) veya None."""
    if not saved or saved["page"] != page_identity(page):
        return None
    for selector in saved["candidates"]:
        locator = page.locator(selector)
        if locator.count() == 1 and locator.is_visible():
            return locator, selector
    return None

"""Adı olmayan tıklanabilir resim / simge öğeleri (ör. yazısı resim olan menü düğmesi).

Seçiciyi yapay zekâ değil bu modül üretir ve sayfada tek öğeyi gösterdiğini doğrular."""
import re
from dataclasses import dataclass

from playwright.sync_api import Error, Page

LIMIT = 20
SHOTS = 8  # görüntüsü alınacak en çok öğe
FIND = """() => {
  const named = (e) => [e, ...e.querySelectorAll('*')].some((n) =>
      (n.getAttribute('aria-label') || n.getAttribute('alt') || n.getAttribute('title') || '').trim())
    || (e.innerText || '').trim();
  const menu = (e) => {
    for (let n = e, i = 0; n && i < 3; n = n.parentElement, i++) {
      const list = n.nextElementSibling;
      if (list && /^(UL|OL|NAV)$/.test(list.tagName))
        return [...list.querySelectorAll('a, button, img[alt]')]
          .map((x) => (x.getAttribute('alt') || x.textContent || '').trim()).filter(Boolean).slice(0, 4);
    }
    return [];
  };
  const unique = (css) => document.querySelectorAll(css).length === 1;
  const selector = (e) => {
    if (e.id && unique('#' + CSS.escape(e.id))) return '#' + CSS.escape(e.id);
    const file = (e.getAttribute('src') || '').split('?')[0].split('/').pop();
    if (file && !/["\\\\]/.test(file)) {
      const css = `${e.tagName.toLowerCase()}[src*="${file}"]`;
      if (unique(css)) return css;
    }
    const path = [];
    for (let n = e; n && n !== document.body; n = n.parentElement) {
      if (n !== e && n.id && unique('#' + CSS.escape(n.id))) { path.unshift('#' + CSS.escape(n.id)); return path.join(' > '); }
      const same = [...n.parentElement.children].filter((c) => c.tagName === n.tagName);
      path.unshift(n.tagName.toLowerCase() + (same.length > 1 ? `:nth-of-type(${same.indexOf(n) + 1})` : ''));
    }
    return ['body', ...path].join(' > ');
  };
  const found = [];
  for (const e of document.querySelectorAll('a, button, [role=button], [onclick], img, svg, input[type=image]')) {
    const box = e.getBoundingClientRect();
    if (box.width < 8 || box.height < 8 || getComputedStyle(e).visibility === 'hidden' || named(e)) continue;
    const owner = e.closest('a, button, [role=button], [onclick]');
    if (owner && owner !== e && (named(owner) || owner.querySelector('img, svg'))) {
      if (named(owner)) continue;
    }
    const under = menu(e);
    if (!owner && getComputedStyle(e).cursor !== 'pointer' && !under.length) continue;
    if (e.matches('a, button, [role=button], [onclick]') && e.querySelector('img, svg')) continue;  // içindeki resim alınır
    found.push({ tag: e.tagName.toLowerCase(), css: selector(e),
      file: (e.getAttribute('src') || '').split('?')[0].split('/').pop().slice(0, 60),
      id: (e.id || e.parentElement?.id || '').slice(0, 40),
      classes: String(e.getAttribute('class') || e.parentElement?.getAttribute('class') || '').slice(0, 40),
      where: (box.top < innerHeight / 3 ? 'üst' : box.top < innerHeight * 2 / 3 ? 'orta' : 'alt') + ' '
        + (box.left < innerWidth / 3 ? 'sol' : box.left < innerWidth * 2 / 3 ? 'orta' : 'sağ'),
      size: `${Math.round(box.width)}x${Math.round(box.height)}`, menu: under });
    if (found.length >= LIMIT_) break;
  }
  return found;
}""".replace("LIMIT_", str(LIMIT))


@dataclass
class Unnamed:
    ref: str      # "@adsiz-1": yapay zekâ hedefte bunu yazar
    css: str      # kodun ürettiği seçici
    about: str
    image: bytes | None = None  # yalnız görüntüden okuma açıksa
    menu: tuple = ()  # üzerine gelince açılan menüdeki adlar


def find(page: Page, images: bool = False) -> list[Unnamed]:
    result = []
    for item in page.evaluate(FIND):
        locator = page.locator(f"css={item['css']}")
        if locator.count() != 1:
            continue
        facts = [item["tag"], item["file"] and f"dosya={item['file']}", item["id"] and f"id={item['id']}",
                 item["classes"] and f"sınıf={item['classes']}", f"yer={item['where']}", f"boyut={item['size']}",
                 item["menu"] and "altında menü: " + ", ".join(m[:30] for m in item["menu"])]
        image = None
        if images and len([r for r in result if r.image]) < SHOTS:
            try:
                image = locator.screenshot(animations="disabled", timeout=3000)
            except Error:
                pass  # görüntüsü alınamayan öğe yalnız metinle anlatılır
        about = re.sub(r"\d{6,}", "***", " · ".join(f for f in facts if f))
        result.append(Unnamed(f"@adsiz-{len(result) + 1}", item["css"], about, image, tuple(item["menu"])))
    return result

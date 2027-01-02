"""Sayfa erişilebilirlik özeti: maskeleme ve "bu öğe sayfada var mı"."""
import re

from app.domain.model import Target

ROLES = ("button", "link", "textbox", "searchbox", "checkbox", "radio", "combobox", "option", "tab",
         "menuitem", "switch", "slider", "spinbutton", "heading", "img")
LINE = re.compile(rf'^\s*- ({"|".join(ROLES)}) "((?:[^"\\]|\\.)*)"')
NUMBERS = re.compile(r"\d(?:[ .-]?\d){3,}")


def interactive_summary(snapshot: str, entered=()) -> str:
    """Yalnız öğe rolü ve adı kalır: düz metinler ve alan değerleri atılır, girilen değerler
    ile uzun numaralar (hesap, kart, kimlik) maskelenir."""
    lines = []
    for line in snapshot.splitlines():
        if not (match := LINE.match(line)):
            continue
        name = match[2]
        for value in sorted(entered, key=len, reverse=True):
            name = name.replace(value, "***")
        lines.append(f'- {match[1]} "{NUMBERS.sub("***", name)[:80]}"')
    return "\n".join(dict.fromkeys(lines))[:6000]


def captioned(target: Target, page: str) -> bool:
    """Kutuya bağlı olmayan yazı (etiketsiz form): koşumda yazıdan sonraki kutu doldurulur, taslak da kabul eder."""
    name = (target.label or "").strip().casefold()
    return bool(name) and any(line.partition(": ")[2].strip().strip('"').rstrip(" :*").casefold() == name
                              for line in page.splitlines())


def on_page(target: Target, page: str) -> bool:
    """Hedef, özette var mı (büyük/küçük harf duyarsız, parça eşleşmesi)."""
    lines = [line.strip().lstrip("- ").casefold() for line in page.splitlines()]
    if target.role:
        return any(line.startswith(target.role.casefold()) and (target.name or "").casefold() in line
                   for line in lines)
    if label := target.label:
        return any(label.casefold() in name for line in lines for name in re.findall(r'"([^"]*)"', line))
    if target.text:
        return any(target.text.casefold() in line for line in lines)
    return False  # test_id ve css özetten doğrulanamaz

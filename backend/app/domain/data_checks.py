"""Veritabanı adımının kuralları: sorgu yalnız okuma olabilir; ekrandaki tutar sayı olarak karşılaştırılır."""
import re
from decimal import Decimal

# Metin, ad ve açıklamaların içindeki sözcükler komut sayılmaz. İç içe açıklama ve tırnaklı köşeli ad
# tanınmaz: geriye kalan işaretlerden yakalanıp reddedilir (sunucu onları farklı okuyabilir).
_IGNORED = re.compile(r"'(?:[^']|'')*'|\"[^\"]*\"|\[[^\]'\"]*\]|--[^\r\n]*|/\*(?:(?!/\*).)*?\*/", re.S)
_UNCLEAR = re.compile(r"['\"\[\]$]|/\*|\*/")
_ESCAPED_TEXT = re.compile(r"(?<![A-Za-z0-9_])[eE]'")  # PostgreSQL E'..\'..'
_WRITES = re.compile(r"(?<![A-Za-z_@#])(insert|update|delete|merge|drop|alter|create|truncate|exec|execute|grant|revoke|"
                     r"deny|into|backup|restore|shutdown|kill|dbcc|bulk|reconfigure|use|set|declare|waitfor|openrowset|"
                     r"openquery|opendatasource|commit|rollback|begin|save|disable|enable|writetext|updatetext|"
                     r"checkpoint|set_config|dblink\w*|xp_\w+|sp_\w+)(?![A-Za-z0-9_])", re.I)
_MACHINE = re.compile(r"-?\d+(\.\d+)?")
_AMBIGUOUS = re.compile(r"-?[1-9]\d{0,2}\.\d{3}")  # elle "1.000" yazan bin demek ister
_CURRENCY = r"[$€£₺]"


def check_read_only(sql: str) -> None:
    """Asıl koruma veritabanı kullanıcısının yalnız okuma yetkisidir; bu denetim yanlışlıkla yazmayı önler."""
    bare = _IGNORED.sub(" ", sql).strip().rstrip(";").strip()
    if _ESCAPED_TEXT.search(sql) or _UNCLEAR.search(bare):
        raise ValueError("sorguda desteklenmeyen yazım var (iç içe açıklama, $, E'...' veya tırnaklı köşeli ad)")
    if not re.match(r"(?i)\(*\s*(select|with)\b", bare):
        raise ValueError("sorgu SELECT (veya WITH) ile başlamalı")
    if ";" in bare:
        raise ValueError("tek sorgu yazın (araya ; koymayın)")
    if found := _WRITES.search(bare):
        raise ValueError(f"yalnız okuma sorgusu yazılabilir ('{found[1]}' kullanılamaz)")


def amount(text: str) -> Decimal:
    """Ekrandaki yazıdan tek tutarı okur: "1.692,67 TL", "$1,692.67", "-$2300.00", "(45,00)".
    Tek ayraçtan sonra tam üç rakam varsa binlik ayracıdır ("1.692" = 1692)."""
    numbers = list(re.finditer(r"\d(?:[\d.,\s]*\d)?", text))
    if len(numbers) != 1:
        raise ValueError("yazıda tek bir tutar olmalı")
    found = numbers[0]
    digits = re.sub(r"\s", " ", found[0])
    marks = [c for c in digits if c in ".,"]
    decimal_mark = None
    if marks:
        last = marks[-1]
        whole, _, rest = digits.rpartition(last)
        grouping = marks.count(last) > 1 or (len(set(marks)) == 1 and len(rest) == 3 and whole not in ("", "0"))
        decimal_mark = None if grouping else last
    whole, rest = digits.rsplit(decimal_mark, 1) if decimal_mark else (digits, "")
    if not (whole.isdigit() or re.fullmatch(r"\d{1,3}(?:([., ])\d{3})(?:\1\d{3})*", whole)) or (rest and not rest.isdigit()):
        raise ValueError("tutarın yazılışı anlaşılamadı")
    plain = re.sub(r"\D", "", whole) + (f".{rest}" if rest else "")
    before, after = text[:found.start()], text[found.end():]
    negative = bool(
        re.search(rf"[-−–](?:{_CURRENCY})?$", before)                # -100, -$2300
        or re.match(rf"\s*[-−–]\s*(?:{_CURRENCY})?\s*$", before)    # yazının başında "- 100"
        or re.match(r"\s*(?:TL|₺)?\s*[-−–]\s*$", after)              # 100,00-
        or (re.search(r"\([^\d()]{0,4}$", before) and re.match(r"[^\d()]{0,4}\)", after)))  # (45,00)
    return -Decimal(plain) if negative else Decimal(plain)


def expected_amount(value: str) -> Decimal:
    """Beklenen değer: veritabanından gelen sayı (nokta ondalıktır) veya ekrandaki gibi yazılmış tutar."""
    value = value.strip()
    return Decimal(value) if _MACHINE.fullmatch(value) and not _AMBIGUOUS.fullmatch(value) else amount(value)

"""Test dosyalarını (YAML) okur ve yazar. Uygulama ayarı: config.py."""
from copy import deepcopy
from pathlib import Path

import yaml

from app.domain.model import CONTAINS, TestCase
from app.domain.values import VARIABLE
from app.domain.values import render


class _NoAliasLoader(yaml.SafeLoader):
    """Takma adlar (&a / *a) küçük bir dosyayı belleği dolduracak kadar büyütebilir."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML takma adı (*) kullanılamaz")
        return super().compose_node(parent, index)


def load_yaml(text: str) -> dict:
    data = yaml.load(text, Loader=_NoAliasLoader)
    if not isinstance(data, dict):
        raise ValueError("anahtar/değer yapısı bekleniyor")
    return data


def expand(data: dict, blocks: dict[str, list]) -> dict:
    """"use" adımlarını bloğun adımlarıyla değiştirir."""
    for section in ("setup", "steps", "teardown"):
        if not isinstance(data.get(section), list):
            continue
        steps = []
        for step in data[section]:
            if isinstance(step, dict) and step.get("action") == "use":
                if step.get("value") not in blocks:
                    raise ValueError(f"adım bloğu bulunamadı: {step.get('value')}")
                steps.extend(deepcopy(blocks[step["value"]]))  # aynı blok iki kez: YAML takma adı oluşmasın
            else:
                steps.append(step)
        data[section] = steps
    return data


def to_yaml(data: dict) -> str:
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def parse_test(text: str, variables: dict[str, str], base: Path | None = None,
               blocks: dict[str, list] | None = None, row: int = 0) -> TestCase:
    """Göreli url'ler yalnızca dosyadan okunan testlerde (base verilince) çözülür."""
    data = expand(load_yaml(text), blocks or {})
    if "data_table" in data:
        raise ValueError("ortak veri tablosu kullanan test yalnız Ainan ekranından koşulur")
    rows = data.pop("data", None)
    _refuse_blank_checks(data, rows)
    if isinstance(rows, list) and rows:
        if not 0 <= row < len(rows) or not isinstance(rows[row], dict):
            raise ValueError("veri satırı bulunamadı")
        variables = {**variables, **{str(k): str(v) for k, v in rows[row].items()}}
    # Sorgudan alınacak değerler koşum sırasında yerine konur: burada {{ad}} olarak kalır.
    for section in ("setup", "steps", "teardown"):
        for step in data.get(section) if isinstance(data.get(section), list) else []:
            if isinstance(step, dict) and isinstance(name := step.get("save_as"), str):
                if variables.get(name, "{{" + name + "}}") != "{{" + name + "}}":
                    raise ValueError(f"'{name}' hem değişken (ortam / test verisi) hem sorgu değişkeni; adını değiştirin")
                variables = {**variables, name: "{{" + name + "}}"}
    data = render(data, variables)
    if rows is not None:
        data["data"] = rows
    for section in ("setup", "steps", "teardown"):
        steps = data.get(section)
        for step in steps if isinstance(steps, list) else []:
            url = step.get("url") if isinstance(step, dict) else None
            if base and isinstance(url, str) and "://" not in url:
                step["url"] = (base / url).resolve().as_uri()
    return TestCase.model_validate(data)


def _refuse_blank_checks(data: dict, rows) -> None:
    """Boş veri hücresi doğrulamayı ve hedefi anlamsız kılar (boş metin her yerde bulunur, boş adlı
    hedef herhangi bir öğedir): kayıtta söylenir."""
    steps = [step for part in ("setup", "steps", "teardown") if isinstance(data.get(part), list)
             for step in data[part] if isinstance(step, dict)]
    for number, row in enumerate(rows if isinstance(rows, list) else [], 1):
        for step in steps if isinstance(row, dict) else []:
            target = step.get("target")
            texts = list(target.values()) if isinstance(target, dict) else []
            if step.get("action") in CONTAINS:
                texts.append(step.get("value"))
            for text in texts:
                used = [n for n in VARIABLE.findall(text) if n in row] if isinstance(text, str) else []
                if used and not VARIABLE.sub(lambda m: str(row.get(m[1]) or "" if m[1] in row else m[0]), text).strip():
                    raise ValueError(f"{number}. veri satırında '{used[0]}' boş: doğrulama anlamsız olur")


def load_test(path: Path, variables: dict[str, str] | None = None, row: int = 0) -> TestCase:
    return parse_test(path.read_text(encoding="utf-8"), variables or {}, path.resolve().parent,
                      row=row)

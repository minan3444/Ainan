"""Test ve ayar dosyalarını okur."""
from pathlib import Path

import yaml

from app.domain.model import TestCase
from app.domain.policy import UrlPolicy

ROOT = Path(__file__).resolve().parents[3]


def _read(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: anahtar/değer yapısı bekleniyor")
    return data


def load_test(path: Path) -> TestCase:
    """Şemasız url (göreli yol), test dosyasının klasörüne göre çözülür."""
    data = _read(path)
    steps = data.get("steps")
    for step in steps if isinstance(steps, list) else []:
        url = step.get("url") if isinstance(step, dict) else None
        if isinstance(url, str) and "://" not in url:
            step["url"] = (path.resolve().parent / url).resolve().as_uri()
    return TestCase.model_validate(data)


def load_config(path: Path = ROOT / "config" / "tap.yaml") -> tuple[UrlPolicy, int, str | None]:
    data = _read(path)
    roots = [ROOT / r for r in data.get("file_roots") or []]
    return UrlPolicy(data.get("allowed_hosts") or [], roots), int(data.get("timeout_ms", 5000)), data.get("browser_channel") or None

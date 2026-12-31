"""Adım türleri: seçme, tuş, yükleme, üzerine gelme, isteğe bağlı tıklama, css/sıra, doğrulamalar."""
from pathlib import Path

import pytest

from app.adapters.ops.config import load_config
from app.adapters.running.runners.web import WebRunner
from app.domain.model import Step

FIXTURES = Path(__file__).parents[1] / "fixtures"
PAGE = (FIXTURES / "controls.html").as_uri()


def steps(*items):
    return [Step.model_validate(item) for item in items]


def test_every_step_type_on_a_real_page(tmp_path):
    flow = steps(
        {"action": "goto", "url": PAGE},
        {"action": "click", "target": {"role": "button", "name": "Kapat"}, "optional": True},
        {"action": "click", "target": {"role": "button", "name": "Kapat"}, "optional": True},
        {"action": "select", "target": {"label": "Vade"}, "value": "12 ay"},
        {"action": "fill", "target": {"css": ".tutar"}, "value": "5000"},
        {"action": "upload", "target": {"label": "Belge"}, "value": "backend/tests/fixtures/demo_login.html"},
        {"action": "press", "target": {"css": ".tutar"}, "value": "Enter"},
        {"action": "assert_text", "target": {"css": "#sonuc"}, "value": "12 ay 5000 demo_login.html"},
        {"action": "assert_url", "value": "#sonuc"},
        {"action": "hover", "target": {"role": "button", "name": "Yardım"}},
        {"action": "assert_visible", "target": {"text": "İpucu metni"}},
        {"action": "assert_hidden", "target": {"css": "#pencere"}},
        {"action": "assert_text", "target": {"role": "listitem", "nth": 1}, "value": "iki"},
        {"action": "swipe", "value": "up"},
        {"action": "back"},
    )
    with WebRunner(load_config(), tmp_path) as runner:
        results = [runner.execute(number, step) for number, step in enumerate(flow, 1)]
    assert [r.error for r in results if not r.passed] == []
    assert results[1].error is None and "atlandı" in results[2].error


@pytest.mark.parametrize("name", ["config/tap.yaml", "backend/tests/fixtures/../../app/cli.py", "C:/Windows/win.ini", "//sunucu/paylasim/a.txt",
                                  "\\\\sunucu\\paylasim\\a.txt"])
def test_upload_cannot_read_outside_allowed_folders(tmp_path, name):
    with WebRunner(load_config(), tmp_path) as runner:
        runner.execute(1, steps({"action": "goto", "url": PAGE})[0])
        result = runner.execute(2, steps({"action": "upload", "target": {"label": "Belge"}, "value": name})[0])
    assert not result.passed and "izinli klasörlerde değil" in result.error


@pytest.mark.parametrize("bad", [
    {"action": "press", "target": {"css": "a"}, "value": "F5"},
    {"action": "assert_visible", "target": {"css": "a"}, "optional": True},
    {"action": "select", "target": {"css": "a"}, "value": "{{secret:x}}"},
    {"action": "assert_url", "target": {"css": "a"}, "value": "x"},
    {"action": "click", "target": {"css": "a", "text": "b"}},
])
def test_invalid_steps_are_rejected(bad):
    with pytest.raises(ValueError):
        Step.model_validate(bad)

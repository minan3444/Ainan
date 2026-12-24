"""Yedek bulucu: yalnız güvenli durumda iyileştirir ve bunu açıkça bildirir."""
import dataclasses

import pytest

from app.adapters.files import load_config
from app.adapters.runners.web import WebRunner
from app.domain.model import Step
from app.domain.policy import UrlPolicy

PAGE = """<!doctype html><meta charset="utf-8"><title>{title}</title>
<label for="u">Kullanıcı adı</label><input id="u">
<button id="login-btn">{button}</button>{extra}
<p id="ok" hidden>Tamam</p>
<script>document.getElementById("login-btn").onclick = () => ok.hidden = false;</script>"""
CLICK = Step(action="click", target={"role": "button", "name": "Giriş"})
SEE = Step(action="assert_visible", target={"role": "button", "name": "Giriş"})


@pytest.fixture
def play(tmp_path):
    config = dataclasses.replace(load_config(), policy=UrlPolicy([], [tmp_path]), timeout_ms=800)

    def run(step, known, title="Giriş ekranı", button="Giriş", extra="", settings=None):
        page = tmp_path / "p.html"
        page.write_text(PAGE.format(title=title, button=button, extra=extra), encoding="utf-8")
        with WebRunner(settings or config, tmp_path / "art", known) as runner:
            runner.execute(1, Step(action="goto", url=page.as_uri()))
            return runner.execute(2, step), runner.learned

    run.config = config
    return run


def test_renamed_button_is_found_and_reported(play):
    result, learned = play(CLICK, {})
    assert result.passed and result.healed is None and learned
    healed, relearned = play(CLICK, learned, button="Oturum aç")
    assert healed.passed and healed.healed == 'button[id="login-btn"]'
    assert relearned == {}  # yedekten gelen koşum kayıtlı bilgiyi değiştirmez


def test_no_healing_when_unsafe(play):
    _, learned = play(CLICK, {})
    assert not play(CLICK, {}, button="Oturum aç")[0].passed                       # kayıt yok
    assert not play(CLICK, learned, button="Oturum aç", title="Başka")[0].passed   # sayfa değişti
    twice = '<button id="login-btn">Sil</button>'
    assert not play(CLICK, learned, button="Oturum aç", extra=twice)[0].passed     # tek eşleşme değil
    off = dataclasses.replace(play.config, healing=False)
    assert not play(CLICK, learned, button="Oturum aç", settings=off)[0].passed
    assert not play(SEE, learned, button="Oturum aç")[0].passed                    # assert asla


def test_secret_fill_is_never_learned_or_healed(play):
    from app.adapters.runners import healing
    secret = Step(action="fill", target={"label": "Kullanıcı adı"}, value="{{secret:x}}")
    assert not healing.applies(secret)

"""Adı olmayan resim düğmesi: sayfa taraması, görüntüden okuma ve tıklayarak açılan pencere."""
import json

import pytest

from app.adapters.ops.config import load_config
from app.adapters.running.runners.web import WebRunner
from app.application.generate import draft_test, read_images
from tests.integration.test_generic_steps import PAGES, run, site  # noqa: F401

GIF = "data:image/gif;base64,R0lGODlhAQABAPAAADFiMQAAACH5BAAAAAAALAAAAAABAAEAAAICRAEAOw=="
PAGES["/banka"] = f"""<title>Banka</title>
<div class="popup" style="position:fixed;inset:0;background:#000">
  <button onclick="this.parentElement.remove()">×</button></div>
<ul><li><span><img class="dugme" src="{GIF}" style="width:200px;height:40px;cursor:pointer"
    onclick="document.querySelector('#alt').hidden = false"></span>
<ul id="alt" hidden><li><a href="#" onclick="window.open('/giris'); return false">
<img alt="Bireysel Giriş" src="{GIF}" style="width:90px;height:20px"></a></li></ul></li></ul>"""


def test_unnamed_button_is_found_and_the_draft_runs(tmp_path, site):  # noqa: F811
    import dataclasses
    from app.domain.policy import UrlPolicy
    config = dataclasses.replace(load_config(), policy=UrlPolicy([site], []), timeout_ms=3000)
    with WebRunner(config, tmp_path) as runner:
        runner.want_images = True
        page = runner.describe_page(f"http://{site}/banka")
    assert runner.popups_closed == 1
    button = runner.unnamed[0]
    assert button.ref == "@adsiz-1" and "Bireysel Giriş" in button.about and button.image
    asked = []

    def read(system, user, image):
        asked.append(image[:4])
        return "İnternet Şubesi"

    assert "görüntüde yazan: İnternet Şubesi" in read_images(read, runner.unnamed)[0].about
    assert asked == [b"\x89PNG"]

    reply = json.dumps({"name": "giriş", "steps": [
        {"action": "goto", "url": "{{base_url}}"},
        {"action": "click", "target": {"css": "@adsiz-1"}},
        {"action": "assert_visible", "target": {"css": "@adsiz-1"}}]})
    case = draft_test(lambda s, u: reply, "internet şubesine tıkla", page, runner.unnamed)
    assert case.steps[1].target.css == button.css != "@adsiz-1"


def test_window_opened_by_a_click_survives_popup_closing(tmp_path, site):  # noqa: F811
    status, seen = run(site, tmp_path, """
  - {action: goto, url: "http://%s/banka", close_popups: true}
  - {action: click, target: {css: "img.dugme"}}
  - {action: click, target: {text: "Bireysel Giriş"}}
  - {action: switch_window, value: new}
  - {action: click, target: {text: "Devam"}}
  - {action: assert_dialog, value: "parolanızı"}
""" % site)
    assert status == "passed", seen


def test_hidden_target_is_reported_before_the_draft_is_accepted(tmp_path, site):  # noqa: F811
    import dataclasses
    from app.domain.model import Step
    from app.domain.policy import UrlPolicy
    config = dataclasses.replace(load_config(), policy=UrlPolicy([site], []), timeout_ms=3000)
    url = f"http://{site}/banka"
    with WebRunner(config, tmp_path) as runner:
        hidden = [Step.model_validate({"action": "click", "target": {"text": "yok böyle bir yazı"}})]
        assert "yok böyle" in runner.hidden_target(url, hidden)
        shown = [Step.model_validate({"action": "hover", "target": {"css": "img.dugme"}})]
        assert runner.hidden_target(url, shown) is None


def test_missing_answer_is_asked_once_more_when_unnamed_elements_exist():
    from app.application.generate import MissingElement
    from app.adapters.running.runners.unnamed import Unnamed
    ok = json.dumps({"name": "x", "steps": [{"action": "goto", "url": "{{base_url}}"},
                                            {"action": "assert_visible", "target": {"css": "@adsiz-1"}}]})
    replies, prompts = ['{"missing": "Şube"}', ok], []
    case = draft_test(lambda s, u: prompts.append(u) or replies.pop(0), "şube görünsün", "- list",
                      [Unnamed("@adsiz-1", "img.a", "img")])
    assert case.steps[1].target.css == "img.a" and "ALTINDAKİ MENÜYE" in prompts[1]
    with pytest.raises(MissingElement):
        draft_test(lambda s, u: '{"missing": "Şube"}', "şube görünsün", "- list", [Unnamed("@adsiz-1", "img.a", "img")])


def test_code_points_the_model_to_the_menu_the_sentence_names():
    from app.adapters.running.runners.unnamed import Unnamed
    seen = []
    ok = json.dumps({"name": "x", "steps": [{"action": "goto", "url": "{{base_url}}"},
                                            {"action": "assert_visible", "target": {"css": "@adsiz-1"}}]})
    draft_test(lambda s, u: seen.append(u) or ok, "BİREYSEL GİRİŞ butonuna tıkla", "- list",
               [Unnamed("@adsiz-1", "img.a", "img", menu=("Bireysel Giriş", "Müşteri Ol"))])
    assert 'İSTEKTE GEÇEN "Bireysel Giriş"' in seen[0] and "Müşteri Ol\" BU" not in seen[0]

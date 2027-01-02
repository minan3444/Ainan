"""Sayfa dışı öğe reddi ve altın veri seti ölçümü (model taklit edilir)."""
import json

import pytest
import yaml

from app.application.evaluate import GOLDEN, evaluate
from app.application.generate import PROMPT_VERSION, SYSTEM, draft_test, requirements
from app.domain.model import Step

PAGE = '- heading "Giriş"\n- textbox "Şifre"\n- button "Giriş yap"'


def reply(*steps):
    end = {"action": "assert_visible", "target": {"text": "Sonuç"}}
    return json.dumps({"name": "n", "steps": [{"action": "goto", "url": "{{base_url}}"}, *steps, end]})


def click(**target):
    return {"action": "click", "target": target}


@pytest.mark.parametrize("target", [{"role": "button", "name": "Sil"}, {"label": "Telefon"},
                                    {"text": "Yok"}, {"css": "#uydurma"}])
def test_element_that_is_not_on_page_is_rejected(target):
    with pytest.raises(ValueError, match="sayfada olmayan öğe"):
        draft_test(lambda s, u: reply(click(**target)), "tıkla", PAGE)


def test_elements_on_page_and_later_pages_are_accepted():
    ok = [{"action": "fill", "target": {"label": "şifre"}, "value": "x"},
          click(role="button", name="giriş"), click(text="Sonraki sayfanın düğmesi"),
          {"action": "assert_visible", "target": {"text": "Hoş geldiniz"}}]
    assert len(draft_test(lambda s, u: reply(*ok), "giriş yap", PAGE).steps) == 6
    assert draft_test(lambda s, u: reply(click(css="#x")), "#x öğesine tıkla", PAGE)


def test_unlinked_caption_is_accepted_as_a_field_label():
    page = '- paragraph: Username\n- textbox\n- button "Log In"'
    fill = {"action": "fill", "target": {"label": "Username"}, "value": "john"}
    assert draft_test(lambda s, u: reply(fill), "Username alanına john yaz", page)
    with pytest.raises(ValueError, match="sayfada olmayan öğe"):
        draft_test(lambda s, u: reply({**fill, "target": {"label": "User"}}), "User alanına john yaz", page)


def test_failure_reason_is_shown_without_program_details():
    stages = []
    with pytest.raises(ValueError, match="Neden: 2. adımda click: gerekli alanlar") as failed:
        draft_test(lambda s, u: reply({"action": "click"}), "bir şeye tıkla", PAGE, tell=stages.append)
    assert "validation error" not in str(failed.value) and "input_value" not in " ".join(stages)
    assert sum(stage.startswith("Hata: ") for stage in stages) == 3


def test_prompt_is_versioned():
    assert PROMPT_VERSION == "draft_v8" and SYSTEM.startswith("Sen bir web testi taslağı yazarısın")


def test_golden_set_is_valid_and_scored():
    data = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    assert 20 <= len(data["cases"]) <= 30
    assert all(c["page"] in data["pages"] and c["expect"] for c in data["cases"])
    expected = {c["sentence"]: c["expect"] for c in data["cases"]}

    def perfect(system, prompt):
        sentence = prompt.split("İstek: ", 1)[1].split("\n", 1)[0]
        if expected[sentence] == "reject":
            return "yapamam"
        steps = []
        for line in expected[sentence]:
            action, _, what = line.partition(" ")
            step = {"action": action}
            if action == "goto":
                step["url"] = "{{base_url}}"
            elif action == "assert_url":
                step["value"] = what
            elif what:
                step["target"] = {"text": what}
            if action in ("fill", "select", "press"):
                step["value"] = "x"
            steps.append(step)
        Step.model_validate(steps[0])
        return json.dumps({"name": "n", "steps": steps})

    report = evaluate(perfect)
    wrong = [c for c in report["cases"] if not c["passed"]]
    assert report["total"] == 20 and not wrong, wrong
    assert evaluate(lambda s, u: "yapamam")["passed"] == sum(e == "reject" for e in expected.values())


def test_missing_element_is_final():
    calls = []

    def complete(system, user):
        calls.append(user)
        return '{"missing": "Telefon numarası"}'

    with pytest.raises(ValueError, match="sayfada yok: Telefon"):
        draft_test(complete, "Telefon numarası yaz", '- button "Giriş"')
    assert len(calls) == 1


def test_sentences_without_a_step_are_reported():
    seen, report = [], {}
    answer = reply({**click(role="button", name="Giriş yap"), "line": 2}).replace('"goto",', '"goto", "line": 1,')
    case = draft_test(lambda s, u: seen.append(u) or answer, "1\tSayfa açılır.\n2\tGiriş yapılır.\n3\tÜrün seçilir.",
                      PAGE, report=report)
    assert "1) Sayfa açılır.\n2) Giriş yapılır.\n3) Ürün seçilir." in seen[0]
    assert len(case.steps) == 3 and report == {"unchecked": False, "skipped": ["3) Ürün seçilir."]}


def test_a_reply_without_sentence_numbers_is_marked_unchecked():
    report = {}
    draft_test(lambda s, u: reply(), "Sayfa açılır. Sonuç görünür.", PAGE, report=report)
    assert report == {"unchecked": True, "skipped": []}


def test_sentences_are_split_without_damaging_values():
    assert requirements("1\tSayfa açılır.\n2) 3.000 TL yazılır\n12.05.2026 tarihi seçilir") == [
        "Sayfa açılır.", "3.000 TL yazılır", "12.05.2026 tarihi seçilir"]
    assert requirements("Listedeki 1. ürüne tıkla. T.C. Kimlik alanı görünür.") == [
        "Listedeki 1. ürüne tıkla.", "T.C. Kimlik alanı görünür."]


def test_one_step_may_cover_several_sentences():
    report = {}
    answer = reply().replace('"goto",', '"goto", "line": "1, 2",')
    draft_test(lambda s, u: answer, "Sayfa açılır.\nYüklendiği görülür.", PAGE, report=report)
    assert report == {"unchecked": False, "skipped": []}


def test_values_missing_from_the_request_are_left_empty():
    report = {}
    fills = [{"action": "fill", "target": {"label": name}, "value": value}
             for name, value in (("Kullanıcı", "Ayşe"), ("Şifre", "valid_password"), ("Kod", "{{kod}}"))]
    case = draft_test(lambda s, u: reply(*fills), "Kullanıcı alanına AYŞE yaz, geçerli şifre gir", PAGE + '''
- textbox "Kullanıcı"
- textbox "Kod"''', report=report)
    assert [s.value for s in case.steps if s.action == "fill"] == ["Ayşe", "", "{{kod}}"]
    assert report["emptied"] == [case.steps[2].target.describe()]


def test_part_of_a_word_or_number_does_not_count_as_written():
    report = {}
    fills = [{"action": "fill", "target": {"label": "Şifre"}, "value": value} for value in ("123", "1234", "Ayşe")]
    case = draft_test(lambda s, u: reply(*fills), "Şifre alanına 1234 yaz, Ayşe'yi ara", PAGE, report=report)
    assert [s.value for s in case.steps if s.action == "fill"] == ["", "1234", "Ayşe"]

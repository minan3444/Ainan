"""Kayıt: sayfada yapılanlar senaryoya dönüşür ve o senaryo yeniden koşulunca geçer."""
import dataclasses
from pathlib import Path

import pytest

from app.adapters.ops.config import load_config
from app.adapters.ops.files import parse_test
from app.adapters.running.recorder import record
from app.adapters.running.runners.web import WebRunner
from app.application.run_test import run_test
from app.domain.values import Secrets

PAGE = (Path(__file__).parents[1] / "fixtures" / "record.html").as_uri()


def use(page):
    page.get_by_label("Kullanıcı adı").fill("demo")
    page.get_by_label("Şifre").fill("cok-gizli-parola")
    page.get_by_label("Vade").select_option(label="12 ay")
    page.get_by_text("Kampanya istemiyorum").click()
    page.get_by_role("button", name="Sil").nth(1).click()
    page.get_by_label("Arama").fill("kredi")
    page.get_by_label("Arama").press("Enter")
    page.locator(".kutu").click()
    page.locator("#sonuc").click(modifiers=["Alt"])


def test_recorded_scenario_replays_and_never_contains_the_password(tmp_path):
    config = load_config()
    source = record(config, PAGE, "Kayıt", tmp_path, drive=use)
    assert "cok-gizli-parola" not in source and "{{secret:password}}" in source
    case = parse_test(source, {})
    assert [s.action for s in case.steps] == [
        "goto", "fill", "fill", "select", "click", "click", "fill", "press", "click", "assert_visible"]
    assert case.steps[5].target.nth == 1 and case.steps[4].target.role == "checkbox"
    secrets = Secrets({"password": ["file"]}, {"TAP_SECRET_PASSWORD": "cok-gizli-parola"})
    results = []
    with WebRunner(dataclasses.replace(config, secrets=secrets), tmp_path) as runner:
        assert run_test(case, runner, results.append), [r.error for r in results if not r.passed]


def test_recording_without_assertion_checks_the_address(tmp_path):
    case = parse_test(record(load_config(), PAGE, "boş", tmp_path, drive=lambda page: None), {})
    assert [s.action for s in case.steps] == ["goto", "assert_url"] and case.steps[1].value == "record.html"


def test_recording_refuses_addresses_outside_the_allow_list(tmp_path):
    with pytest.raises(PermissionError):
        record(load_config(), "https://baska.example/", "x", tmp_path, drive=lambda page: None)


def test_page_scripts_cannot_inject_steps(tmp_path):
    def attack(page):
        for forged in ('{action: "upload", target: {css: "a"}, value: "x"}',
                       '{action: "fill", target: {css: "a"}, value: "{{secret:password}}"}'):
            page.evaluate(f"window.tapRecord({forged}).catch(() => 0)")

    case = parse_test(record(load_config(), PAGE, "x", tmp_path, drive=attack), {})
    assert [s.action for s in case.steps] == ["goto", "assert_url"]


def test_alt_click_on_numbers_and_repeated_text_checks_the_value(tmp_path):
    def check(page):
        for cell in ("tr:nth-child(1) td:nth-child(2)", "#t", "tr:nth-child(2) td:nth-child(1)"):
            page.locator(cell).click(modifiers=["Alt"])

    config = load_config()
    source = record(config, PAGE, "Tutar", tmp_path, drive=check)
    case = parse_test(source, {})
    assert [(s.action, s.value) for s in case.steps[1:]] == [
        ("assert_text", "$10.45"), ("assert_text", "$1692.67"), ("assert_visible", None)]
    with WebRunner(config, tmp_path) as runner:
        assert run_test(case, runner, [].append)
    results = []
    with WebRunner(config, tmp_path) as runner:  # aynı tutar başka sütunda dursa da yakalanır
        assert not run_test(parse_test(source.replace("record.html", "record.html#degisti"), {}), runner,
                            results.append)
    assert [r.passed for r in results] == [True, False]


def test_exact_text_does_not_accept_a_part_of_the_text(tmp_path):
    source = ("name: tam\nsteps:\n"
              f"  - {{action: goto, url: '{PAGE}'}}\n"
              "  - {action: assert_exact_text, target: {css: '#t'}, value: '$1692.67'}\n"
              "  - {action: assert_text, target: {css: '#t'}, value: '1692'}\n"
              "  - {action: assert_exact_text, target: {css: '#t'}, value: '1692'}\n")
    config = dataclasses.replace(load_config(), timeout_ms=2000)
    results = []
    with WebRunner(config, tmp_path) as runner:
        assert not run_test(parse_test(source, {}), runner, results.append)
    assert [r.passed for r in results] == [True, True, True, False]

import dataclasses
from pathlib import Path

import pytest

from app.adapters.ops.config import ROOT, load_config
from app.adapters.ops.files import load_test
from app.adapters.running.runners.web import WebRunner
from app.application.run_test import run_test
from app.cli import main
from app.domain.policy import UrlPolicy

LOGIN = ROOT / "examples" / "login.yaml"


def run(test, tmp_path, **overrides):
    results = []
    config = dataclasses.replace(load_config(), timeout_ms=1500, **overrides)
    with WebRunner(config, tmp_path / "art") as runner:
        passed = run_test(test, runner, results.append)
    return passed, results, runner.blocked


def variant(tmp_path, old, new):
    text = LOGIN.read_text(encoding="utf-8")
    text = text.replace("../backend/tests/fixtures", (ROOT / "backend/tests/fixtures").as_uri())
    path = tmp_path / "t.yaml"
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


def test_login_passes(tmp_path):
    passed, results, _ = run(load_test(LOGIN), tmp_path)
    assert passed and len(results) == 5


def test_broken_assert_fails_with_screenshot(tmp_path):
    test = load_test(variant(tmp_path, '{text: "Hoş geldiniz"}', "{text: Yok}"))
    passed, results, _ = run(test, tmp_path)
    assert not passed
    assert Path(results[-1].screenshot).is_file()


def test_failed_fill_does_not_leak_value(tmp_path):
    test = load_test(variant(tmp_path, '{label: "Şifre"}', "{label: Yok}"))
    passed, results, _ = run(test, tmp_path)
    assert not passed
    assert "demo-only-pass" not in results[-1].model_dump_json()


@pytest.mark.parametrize("old, new", [
    ("action: click", "action: evaluate"),
    ("value: demo\n", "value: demo\n    extra: 1\n"),
    ("  - action: assert_visible\n    target: {text: \"Hoş geldiniz\"}\n", ""),
])
def test_invalid_file_is_rejected(tmp_path, old, new, capsys):
    assert main(["run", str(variant(tmp_path, old, new))]) == 2
    assert "demo-only-pass" not in capsys.readouterr().err


def test_missing_file():
    assert main(["run", "yok.yaml"]) == 2


@pytest.mark.parametrize("url", [
    "https://example.com/", "http://169.254.169.254/", "file:///C:/Windows/win.ini",
    "file://server/share/a.html", "javascript:alert(1)", "http://ok.test@evil.test/",
    "http://ok.test.evil.test/",
])
def test_policy_blocks(url):
    assert not UrlPolicy(["ok.test"], [ROOT / "backend/tests/fixtures"]).allows(url)


def test_policy_blocks_path_escape():
    fixtures = ROOT / "backend/tests/fixtures"
    assert not UrlPolicy([], [fixtures]).allows(fixtures.as_uri() + "/../../../CLAUDE.md")


def test_page_cannot_call_unlisted_host(tmp_path):
    (tmp_path / "p.html").write_text(
        "<p>hazir</p><img src='http://blocked.invalid/x.png?token=abc'>"
        "<script>new WebSocket('ws://socket.invalid/')</script>", encoding="utf-8")
    (tmp_path / "t.yaml").write_text(
        "name: n\nsteps:\n  - {action: goto, url: p.html}\n"
        "  - {action: assert_visible, target: {text: hazir}}\n", encoding="utf-8")
    passed, _, blocked = run(load_test(tmp_path / "t.yaml"), tmp_path, policy=UrlPolicy([], [tmp_path]))
    assert passed
    assert "http://blocked.invalid/x.png" in blocked
    assert "ws://socket.invalid/" in blocked


def test_tap_run_command_runs_a_file(capsys):
    """En temel komut uçtan uca: `tap run examples/login.yaml`."""
    assert main(["run", str(LOGIN)]) == 0
    assert "SONUÇ: GEÇTİ" in capsys.readouterr().out

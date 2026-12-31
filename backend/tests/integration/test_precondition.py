"""Ön koşul: kalırsa test adımları koşmaz, temizlik yine çalışır, sonuç "hata"dır."""
from app.adapters.running.execution import execute
from app.adapters.ops.config import load_config
from app.adapters.ops.files import parse_test
from app.application.run_test import PRECONDITION, PreconditionFailed, run_test
from app.domain.model import StepResult

import pytest

CASE = """name: T
setup:
  - {action: click, target: {text: Giris}}
steps:
  - {action: assert_visible, target: {text: Sonuc}}
teardown:
  - {action: click, target: {text: Cikis}}
"""


class Fake:
    def __init__(self, failing):
        self.failing, self.seen = failing, []

    def execute(self, number, step):
        self.seen.append((number, step.target.text))
        ok = step.target.text != self.failing
        return StepResult(number=number, description=f"{step.action} {step.target.text}", passed=ok,
                          error=None if ok else "bulunamadı")


def test_failed_precondition_skips_steps_but_cleans_up():
    runner = Fake("Giris")
    with pytest.raises(PreconditionFailed, match=PRECONDITION):
        run_test(parse_test(CASE, {}), runner)
    assert runner.seen == [(1, "Giris"), (3, "Cikis")]


def test_steps_are_numbered_after_precondition():
    runner = Fake(None)
    assert run_test(parse_test(CASE, {}), runner)
    assert runner.seen == [(1, "Giris"), (2, "Sonuc"), (3, "Cikis")]


def test_failed_step_is_a_failure_not_a_precondition_error():
    assert not run_test(parse_test(CASE, {}), Fake("Sonuc"))


def test_precondition_uses_shared_steps():
    blocks = {"Giriş": [{"action": "click", "target": {"text": "Giris"}}]}
    case = parse_test("name: T\nsetup:\n  - {action: use, value: Giriş}\nsteps:\n  - {action: assert_visible, target: {text: A}}\n",
                      {}, blocks=blocks)
    assert [s.action for s in case.setup] == ["click"]


def test_run_result_is_error_with_reason(tmp_path, monkeypatch):
    from contextlib import contextmanager

    runner = Fake("Giris")
    runner.learned = {}
    monkeypatch.setattr("app.adapters.running.execution.open_runner", contextmanager(lambda *args: (yield runner)))
    job = {"source": CASE, "variables": {}, "blocks": {}, "row": 0, "known": {}}
    status, error, _, tries = execute(job, load_config(), tmp_path, lambda r: None)
    assert (status, tries) == ("error", 1)
    assert error.startswith(PRECONDITION)

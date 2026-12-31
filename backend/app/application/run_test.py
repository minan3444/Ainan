"""Koşum akışı. Pass/fail yalnızca runner'ın deterministik sonucudur."""
import logging
from collections.abc import Callable
from typing import Protocol

from app.domain.model import Step, StepResult, TestCase

log = logging.getLogger("tap")


PRECONDITION = "Ön koşul sağlanamadı"


class PreconditionFailed(ValueError):
    """Test adımlarına hiç geçilemedi: sonuç "kaldı" değil "hata"dır."""


class Cancelled(Exception):
    """Kullanıcı koşumu durdurdu: kalan adımlar koşmaz, temizlik adımları yine çalışır."""


class Runner(Protocol):
    def execute(self, number: int, step: Step) -> StepResult: ...


def run_test(test: TestCase, runner: Runner,
             on_result: Callable[[StepResult], bool | None] = lambda r: None) -> bool:
    """İlk başarısız adımda durur; teardown her durumda çalışır (en iyi çaba).
    Ön koşul adımı kalırsa PreconditionFailed yükselir; test adımları koşmaz.
    on_result doğru dönerse (iptal istendi) Cancelled yükselir."""
    def execute(number: int, step: Step, stoppable: bool = True) -> bool:
        result = runner.execute(number, step)
        stop = on_result(result)
        log.info("step_finished", extra={"data": result.model_dump(exclude_none=True, exclude={"page"})})
        if not result.passed:
            failures.append(result)
        if stop and stoppable:
            raise Cancelled
        return result.passed

    failures: list[StepResult] = []
    try:
        if not all(execute(n, step) for n, step in enumerate(test.setup, 1)):
            failed = failures[0]
            raise PreconditionFailed(f"{PRECONDITION}: {failed.number}. {failed.description}: {failed.error or 'adım kaldı'}")
        return all(execute(n, step) for n, step in enumerate(test.steps, len(test.setup) + 1))
    finally:
        for n, step in enumerate(test.teardown, len(test.setup) + len(test.steps) + 1):
            execute(n, step, stoppable=False)

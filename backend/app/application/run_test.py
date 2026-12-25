"""Koşum akışı. Pass/fail yalnızca runner'ın deterministik sonucudur."""
import logging
from collections.abc import Callable
from typing import Protocol

from app.domain.model import Step, StepResult, TestCase

log = logging.getLogger("tap")


class Runner(Protocol):
    def execute(self, number: int, step: Step) -> StepResult: ...


def run_test(test: TestCase, runner: Runner,
             on_result: Callable[[StepResult], None] = lambda r: None) -> bool:
    """İlk başarısız adımda durur; teardown her durumda çalışır (en iyi çaba)."""
    def execute(number: int, step: Step) -> bool:
        result = runner.execute(number, step)
        on_result(result)
        log.info("step_finished", extra={"data": result.model_dump(exclude_none=True, exclude={"page"})})
        return result.passed

    try:
        return all(execute(n, step) for n, step in enumerate(test.steps, 1))
    finally:
        for n, step in enumerate(test.teardown, len(test.steps) + 1):
            execute(n, step)

"""Koşum akışı. Pass/fail yalnızca runner'ın deterministik sonucudur."""
from collections.abc import Callable
from typing import Protocol

from app.domain.model import Step, StepResult, TestCase


class Runner(Protocol):
    def execute(self, number: int, step: Step) -> StepResult: ...


def run_test(test: TestCase, runner: Runner,
             on_result: Callable[[StepResult], None] = lambda r: None) -> bool:
    """İlk başarısız adımda durur."""
    for number, step in enumerate(test.steps, 1):
        result = runner.execute(number, step)
        on_result(result)
        if not result.passed:
            return False
    return True

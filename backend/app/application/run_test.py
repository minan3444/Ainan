"""Koşum akışı. Pass/fail yalnızca runner'ın deterministik sonucudur."""
import logging
from collections.abc import Callable
from typing import Protocol
from urllib.parse import quote

from app.domain.model import TAKES_SAVED, Step, StepResult, TestCase
from app.domain.values import VARIABLE, render

log = logging.getLogger("tap")


PRECONDITION = "Ön koşul sağlanamadı"


class PreconditionFailed(ValueError):
    """Test adımlarına hiç geçilemedi: sonuç "kaldı" değil "hata"dır."""


class Cancelled(Exception):
    """Kullanıcı koşumu durdurdu: kalan adımlar koşmaz, temizlik adımları yine çalışır."""


class Runner(Protocol):
    def execute(self, number: int, step: Step) -> StepResult: ...


def run_test(test: TestCase, runner: Runner,
             on_result: Callable[[StepResult], bool | None] = lambda r: None,
             query: Callable[[int, Step], str] | None = None) -> bool:
    """İlk başarısız adımda durur; teardown her durumda çalışır (en iyi çaba).
    Ön koşul adımı kalırsa PreconditionFailed yükselir; test adımları koşmaz.
    on_result doğru dönerse (iptal istendi) Cancelled yükselir.
    query: db_value adımının sorgusunu çalıştırıp tek değeri döner; değer hiçbir yere yazılmaz."""
    saved: dict[str, str] = {}
    names = {s.save_as for s in (*test.setup, *test.steps, *test.teardown) if s.save_as}

    def fetch(number: int, step: Step) -> StepResult:
        description, error = f"db_value {step.source} → {step.save_as}", None
        try:
            if not query:
                raise ValueError("bu koşumda veritabanı bağlantısı yok (testi Ainan ekranından koşun)")
            value = query(number, step)
            if not value.strip() or "{{" in value:  # boş değer her karşılaştırmayı geçirir; {{secret:..}} açılırdı
                raise ValueError("sorgudan gelen değer boş veya {{ }} içeriyor")
            saved[step.save_as] = value
        except ValueError as exc:
            error = str(exc)
        return StepResult(number=number, description=description, passed=error is None, error=error)

    def run_with_saved(number: int, step: Step) -> StepResult:
        used = set(VARIABLE.findall(step.value or "")) & names if step.action in TAKES_SAVED else set()
        if used - saved.keys():  # sorgu çalışmadıysa sayfaya "{{ad}}" yazılmaz
            return StepResult(number=number, description=f"{step.action} {step.target.describe()}", passed=False,
                              error="veritabanı değeri alınamadığı için adım çalışmadı")
        if used:
            known = {name: "{{" + name + "}}" for name in VARIABLE.findall(step.value)}  # ör. {{secret}} kalır
            step = step.model_copy(update={"value": render(step.value, {**known, **saved})})
        result = runner.execute(number, step)
        if used and not result.passed and step.action != "assert_number":  # ileti beklenen değeri içerebilir
            result = result.model_copy(update={"error": "veritabanından alınan değerle adım başarısız"})
        return hidden(result)

    def hidden(result: StepResult) -> StepResult:
        """Alınan değerler hata ve kanıt metinlerine de sızmaz."""
        changed = {}
        for field in ("error", "evidence", "page"):
            text = getattr(result, field, None)
            for value in sorted(saved.values(), key=len, reverse=True):
                if isinstance(text, str) and len(value) >= 3:
                    text = changed[field] = text.replace(value, "***").replace(quote(value), "***")
        return result.model_copy(update=changed) if changed else result

    def execute(number: int, step: Step, stoppable: bool = True) -> bool:
        if step.action == "db_value":
            result = fetch(number, step)
        else:
            result = run_with_saved(number, step)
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

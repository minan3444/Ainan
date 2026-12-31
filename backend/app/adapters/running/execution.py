"""Bir işi tarayıcıda koşar. Merkezdeki worker ve uzak ajan aynı yolu kullanır."""
import dataclasses
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

from app.adapters.running import devices
from app.adapters.ops.config import Config
from app.adapters.ops.files import parse_test
from app.adapters.ops.logs import log, redact
from app.adapters.running.runners.api import ApiRunner
from app.adapters.running.runners.mobile import MobileRunner
from app.adapters.running.runners.web import WebRunner
from app.application.run_test import Cancelled, PreconditionFailed, run_test
from app.domain.model import Step, StepResult, TestCase


def _variables(job: dict) -> dict:
    account = job.get("account")
    return {**job["variables"], "account_user": account["user"]} if account else job["variables"]


def job_test(job: dict) -> TestCase:
    return parse_test(job["source"], _variables(job), blocks=job["blocks"], row=job["row"])


def step_at(test: TestCase, number: int) -> Step:
    """Koşum sonucundaki adım numarasının adımı (ön koşul, test, temizlik sırasıyla)."""
    steps = [*test.setup, *test.steps, *test.teardown]
    if not 1 <= number <= len(steps):
        raise ValueError("adım bulunamadı")
    return steps[number - 1]


@contextmanager
def open_runner(config: Config, platform: str, folder: Path, known: dict | None = None, team: int = 0,
                visible: bool = False):
    """Senaryonun platformuna göre tarayıcı, tarayıcısız API veya havuzdan ayrılan mobil cihaz."""
    if platform == "api":
        with ApiRunner(config, folder) as runner:
            yield runner
    elif platform == "web":
        with WebRunner(config, folder, known, headless=not visible, team=team) as runner:
            yield runner
    else:
        with devices.lease(config.devices, platform) as device:
            with MobileRunner(config, folder, device) as runner:
                yield runner


def execute(job: dict, config: Config, folder: Path,
            on_step: Callable[[StepResult], bool | None],
            query: Callable[[int, Step], str] | None = None) -> tuple[str, str | None, dict, int]:
    """job: source, variables, blocks, row, known, account. Döner: (durum, hata, öğrenilen bulucular, deneme sayısı). Kalan test retries kadar
    baştan denenir; hata (error) tekrar denenmez.

    İzinli adresler ve gizli değerler koşan makinenin kendi ayarından gelir.
    """
    try:
        account, test = job.get("account"), job_test(job)
        variables = _variables(job)
        if test.account and not account:
            raise ValueError(f"tanımsız test hesabı havuzu: {test.account} (config/tap.yaml: accounts)")
        local = dataclasses.replace(config, variables=variables)
        if account:
            local = dataclasses.replace(local, secrets=config.secrets.alias("account", account["password"]))
        for tries in range(1, config.retries + 2):
            with open_runner(local, test.platform, folder, job["known"], job.get("team", 0),
                             job.get("visible", False)) as runner:
                passed = run_test(test, runner, on_step, query)
            if passed:
                break
    except Cancelled:
        return "cancelled", None, {}, tries
    except PreconditionFailed as exc:  # hata sayılır, tekrar denenmez
        return "error", redact(str(exc).splitlines()[0]), {}, tries
    except Exception as exc:  # tek bir bozuk iş worker'ı durdurmamalı
        log.exception("run_error")
        message = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        return "error", redact(message), {}, 1
    # yalnız sağlam koşumdan öğren
    return ("passed", None, runner.learned, tries) if passed else ("failed", None, {}, tries)

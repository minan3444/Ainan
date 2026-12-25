"""API testi: tarayıcı açmadan istek atar ve yanıtı doğrular. Çerezler adımlar arasında korunur."""
from pathlib import Path

from playwright.sync_api import APIRequestContext, Error, sync_playwright

from app.adapters.files import Config
from app.adapters.logs import redact
from app.domain.model import Step, StepResult


def check_response(request: APIRequestContext, policy, step: Step, timeout: int) -> None:
    """Sayfa süzgecinden geçmediği için adres burada denetlenir; yönlendirme izlenmez."""
    if not (step.url.startswith(("http://", "https://")) and policy.allows(step.url)):
        raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
    headers = {"Content-Type": "application/json"} if step.body else None
    reply = request.fetch(step.url, method=step.method or "GET", data=step.body, headers=headers,
                          max_redirects=0, timeout=timeout)
    try:  # hata mesajına yanıt içeriği yazılmaz
        expected = step.status or 200
        if reply.status != expected:
            raise AssertionError(f"beklenen durum {expected}, gelen {reply.status}")
        if step.value and step.value not in reply.text():
            raise AssertionError("yanıtta beklenen metin yok")
    finally:
        reply.dispose()


def describe(step: Step) -> str:
    return f"{step.action} {step.method or 'GET'} {step.url}"


class ApiRunner:
    def __init__(self, config: Config, artifacts: Path):
        self.policy, self.timeout = config.policy, config.timeout_ms
        self.blocked: list[str] = []
        self.learned: dict = {}

    def __enter__(self):
        self._pw = sync_playwright().start()
        try:
            self._request = self._pw.request.new_context()
        except Exception:
            self._pw.stop()
            raise
        return self

    def __exit__(self, *exc):
        self._request.dispose()
        self._pw.stop()

    def execute(self, number: int, step: Step) -> StepResult:
        try:
            check_response(self._request, self.policy, step, self.timeout)
        except (Error, AssertionError, PermissionError) as exc:
            error = redact((str(exc).strip() or type(exc).__name__).splitlines()[0])
            if step.value:
                error = error.replace(step.value, "***")
            return StepResult(number=number, description=describe(step), passed=False, error=error)
        return StepResult(number=number, description=describe(step), passed=True)

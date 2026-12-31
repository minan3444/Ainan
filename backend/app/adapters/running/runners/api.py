"""API testi: tarayıcı açmadan istek atar ve yanıtı doğrular. Çerezler adımlar arasında korunur."""
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import APIRequestContext, Error, sync_playwright

from app.adapters.ops.config import Config
from app.adapters.ops.logs import redact, register_secret
from app.domain.model import Step, StepResult
from app.domain.values import SECRET, Secrets

LOCAL = ("localhost", "127.0.0.1", "::1")


def _reveal(text: str, url: str, secrets: Secrets, escape=lambda value: value) -> str:
    """{{secret:ad}} yerine değeri koyar; yalnız sırra izin verilen siteye ve şifreli bağlantıda."""
    if not SECRET.search(text):
        return text
    parts = urlsplit(url)
    if parts.scheme != "https" and parts.hostname not in LOCAL:
        raise PermissionError("sır yalnız https adresine gönderilir")

    def replace(match):
        value, _ = secrets.resolve(match[0], parts.netloc.lower())
        register_secret(value)
        return escape(value)

    return SECRET.sub(replace, text)


def check_response(request: APIRequestContext, policy, secrets: Secrets, step: Step, timeout: int) -> None:
    """Sayfa süzgecinden geçmediği için adres burada denetlenir; yönlendirme izlenmez."""
    if not (step.url.startswith(("http://", "https://")) and policy.allows(step.url)):
        raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
    headers = {"Content-Type": "application/json"} if step.body else {}
    headers.update({name: _reveal(value, step.url, secrets) for name, value in (step.headers or {}).items()})
    body = step.body and _reveal(step.body, step.url, secrets, lambda value: json.dumps(value)[1:-1])
    reply = request.fetch(step.url, method=step.method or "GET", data=body, headers=headers or None,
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
        self.policy, self.secrets, self.timeout = config.policy, config.secrets, config.timeout_ms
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
            check_response(self._request, self.policy, self.secrets, step, self.timeout)
        except (Error, AssertionError, PermissionError) as exc:
            error = redact((str(exc).strip() or type(exc).__name__).splitlines()[0])
            if step.value:
                error = error.replace(step.value, "***")
            return StepResult(number=number, description=describe(step), passed=False, error=error)
        return StepResult(number=number, description=describe(step), passed=True)

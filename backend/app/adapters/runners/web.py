"""Playwright (Chromium) runner."""
from pathlib import Path

from playwright.sync_api import Error, expect, sync_playwright

from app.domain.model import Step, StepResult, Target
from app.domain.policy import UrlPolicy


class WebRunner:
    def __init__(self, policy: UrlPolicy, artifacts: Path, timeout_ms: int = 5000,
                 channel: str | None = None):
        self.policy, self.artifacts, self.timeout = policy, artifacts, timeout_ms
        self.channel = channel
        self.blocked: list[str] = []

    def __enter__(self):
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch(channel=self.channel)
            context = self._browser.new_context(service_workers="block")
            context.set_default_timeout(self.timeout)
            context.route("**/*", self._filter)
            context.route_web_socket("**/*", self._filter_socket)
            self.page = context.new_page()
        except Exception:
            self._pw.stop()
            raise
        return self

    def __exit__(self, *exc):
        self._browser.close()
        self._pw.stop()

    def _filter(self, route):
        url = route.request.url
        if self.policy.allows(url):
            route.continue_()
        else:
            self.blocked.append(url.split("?")[0])
            route.abort()

    def _filter_socket(self, socket):
        if self.policy.allows(socket.url):
            socket.connect_to_server()
        else:
            # connect_to_server çağrılmazsa sunucuya hiç bağlanılmaz.
            # (close() sync API'de burada kilitleniyor.)
            self.blocked.append(socket.url.split("?")[0])

    def _find(self, t: Target):
        if t.role:
            return self.page.get_by_role(t.role, name=t.name, exact=True) if t.name \
                else self.page.get_by_role(t.role)
        if t.label:
            return self.page.get_by_label(t.label, exact=True)
        if t.text:
            return self.page.get_by_text(t.text)
        return self.page.get_by_test_id(t.test_id)

    def execute(self, number: int, step: Step) -> StepResult:
        # Girilen değer (step.value) hiçbir çıktıya yazılmaz.
        what = step.url if step.action == "goto" else step.target.describe()
        description = f"{step.action} {what}"
        try:
            if step.action == "goto":
                if not self.policy.allows(step.url):
                    raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
                self.page.goto(step.url)
            elif step.action == "fill":
                self._find(step.target).fill(step.value)
            elif step.action == "click":
                self._find(step.target).click()
            else:
                expect(self._find(step.target)).to_be_visible(timeout=self.timeout)
            self._check_location()
        except (Error, AssertionError, PermissionError) as exc:
            # Yalnızca ilk satır: ayrıntılı Playwright günlüğü girilen değeri içerebilir.
            error = (str(exc).strip() or type(exc).__name__).splitlines()[0]
            if step.value:
                error = error.replace(step.value, "***")
            return StepResult(number=number, description=description, passed=False,
                              error=error, screenshot=self._screenshot(number))
        return StepResult(number=number, description=description, passed=True)

    def _check_location(self):
        """Yönlendirme veya tıklama izinsiz bir sayfaya götürdüyse durdur."""
        for page in self.page.context.pages:
            url = page.url
            if url != "about:blank" and not self.policy.allows(url):
                raise PermissionError("sayfa izin listesi dışındaki bir adrese geçti")

    def _screenshot(self, number: int) -> str | None:
        self.artifacts.mkdir(parents=True, exist_ok=True)
        path = self.artifacts / f"step-{number}.png"
        try:
            self.page.screenshot(path=str(path), mask=[self.page.locator("input, textarea")])
        except Error:
            return None
        return str(path)

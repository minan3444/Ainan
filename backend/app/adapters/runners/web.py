"""Playwright (Chromium) runner."""
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error, expect, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app.adapters.files import Config
from app.adapters.logs import log, redact, register_secret
from app.adapters.runners import healing
from app.domain.model import Step, StepResult, Target


class WebRunner:
    def __init__(self, config: Config, artifacts: Path, known: dict | None = None):
        """known: önceki başarılı koşumlardan adım bilgileri (yedek bulucu için)."""
        self.policy, self.secrets, self.artifacts = config.policy, config.secrets, artifacts
        self.timeout, self.channel = config.timeout_ms, config.browser_channel
        self.blocked: list[str] = []
        self.known = known if config.healing else None
        self.learned: dict[str, dict] = {}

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
            self._block(url)
            route.abort()

    def _filter_socket(self, socket):
        if self.policy.allows(socket.url):
            socket.connect_to_server()
        else:
            # connect_to_server çağrılmazsa sunucuya hiç bağlanılmaz.
            # (close() sync API'de burada kilitleniyor.)
            self._block(socket.url)

    def _block(self, url: str):
        address = url.split("?")[0]  # sorgu kısmı token içerebilir
        self.blocked.append(address)
        log.warning("request_blocked", extra={"data": {"url": address}})

    def _fill(self, step: Step, locator):
        url = urlsplit(self.page.url)
        site = "file" if url.scheme == "file" else url.netloc.lower()
        value, is_secret = self.secrets.resolve(step.value, site)
        if is_secret:
            register_secret(value)
        locator.fill(value)

    def _locate(self, step: Step):
        """(locator, yedek seçici veya None). Asıl hedef bulunursa bilgisi öğrenilir."""
        locator = self._find(step.target)
        if self.known is None or not healing.applies(step):
            return locator, None
        step_key = healing.key(step)
        try:
            locator.wait_for(state="visible", timeout=self.timeout)
        except PlaywrightTimeout:
            found = healing.find(self.page, self.known.get(step_key))
            if not found:
                raise
            log.warning("locator_healed", extra={"data": {"selector": found[1]}})
            return found
        self.learned[step_key] = {"page": healing.page_identity(self.page),
                                  "candidates": locator.evaluate(healing.CAPTURE)}
        return locator, None

    def _find(self, t: Target):
        if t.role:
            return self.page.get_by_role(t.role, name=t.name, exact=True) if t.name \
                else self.page.get_by_role(t.role)
        if t.label:
            return self.page.get_by_label(t.label, exact=True)
        if t.text:
            return self.page.get_by_text(t.text)
        return self.page.get_by_test_id(t.test_id)

    def describe_page(self, url: str) -> str:
        """Sayfanın erişilebilirlik özeti (rol ve adlar)."""
        if not self.policy.allows(url):
            raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
        self.page.goto(url)
        self._check_location()
        return self.page.locator("body").aria_snapshot()[:8000]

    def execute(self, number: int, step: Step) -> StepResult:
        # Girilen değer (step.value) hiçbir çıktıya yazılmaz.
        what = step.url if step.action == "goto" else step.target.describe()
        description = f"{step.action} {what}"
        healed = None
        try:
            if step.action == "goto":
                if not self.policy.allows(step.url):
                    raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
                self.page.goto(step.url)
            elif step.action in ("fill", "click"):
                locator, healed = self._locate(step)
                if step.action == "fill":
                    self._fill(step, locator)
                else:
                    locator.click()
            elif step.action == "assert_visible":
                expect(self._find(step.target)).to_be_visible(timeout=self.timeout)
            else:
                expect(self._find(step.target)).to_contain_text(step.value, timeout=self.timeout)
            self._check_location()
        except (Error, AssertionError, PermissionError) as exc:
            # Yalnızca ilk satır: ayrıntılı Playwright günlüğü girilen değeri içerebilir.
            error = redact((str(exc).strip() or type(exc).__name__).splitlines()[0])
            if step.value:
                error = error.replace(step.value, "***")
            return StepResult(number=number, description=description, passed=False,
                              error=error, screenshot=self._screenshot(number))
        return StepResult(number=number, description=description, passed=True, healed=healed)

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
            self.page.screenshot(path=str(path), mask=[self.page.locator("input, textarea")],
                                 mask_color="#8a94a6")
        except Error:
            return None
        return str(path)

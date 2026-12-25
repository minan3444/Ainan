"""Playwright runner: Chromium (Edge / Chrome), Firefox ve WebKit (Safari motoru)."""
import re
from collections import deque
from pathlib import Path
from urllib.parse import quote, urlsplit

from playwright.sync_api import Error, expect, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app.adapters.files import ROOT, Config
from app.adapters.logs import log, redact, register_secret
from app.adapters.runners import checks, healing, popups
from app.domain.model import Step, StepResult, Target
from app.domain.page import interactive_summary


def _bare(url: str) -> str:
    """Sorgu ve parça kısmı token veya girilen değer içerebilir."""
    return url.split("?")[0].split("#")[0][:200]


BROWSERS = ("chromium", "firefox", "webkit")


WATCH_DELAY_MS = 700  # pencere gösterilirken adımlar izlenebilsin


class WebRunner:
    def __init__(self, config: Config, artifacts: Path, known: dict | None = None,
                 headless: bool = True, team: int = 0):
        """known: önceki başarılı koşumlardan adım bilgileri (yedek bulucu için).
        team: görüntü referansları ekibe göre ayrılır."""
        self.policy, self.secrets, self.artifacts = config.policy, config.secrets, artifacts
        self.timeout, self.channel = config.timeout_ms, config.browser_channel
        self.headless, self.team = headless, team
        self.config_url = config.variables.get("base_url", "")
        self.engine = config.variables.get("browser") or config.browser
        self.baselines, self.tolerance = config.baseline_dir, config.visual_tolerance
        self._number, self._shot = 0, None
        self.blocked: list[str] = []
        self.known = known if config.healing else None
        self.learned: dict[str, dict] = {}
        self.problems: deque[str] = deque(maxlen=10)  # son konsol ve ağ hataları
        self.entered: set[str] = set()                # alanlara yazılanlar kanıtta görünmez

    def __enter__(self):
        if self.engine not in BROWSERS:
            raise ValueError(f"tarayıcı şunlardan biri olmalı: {', '.join(BROWSERS)}")
        self._pw = sync_playwright().start()
        try:
            self._browser = getattr(self._pw, self.engine).launch(
                channel=self.channel if self.engine == "chromium" else None, headless=self.headless,
                slow_mo=0 if self.headless else WATCH_DELAY_MS)
            context = self._browser.new_context(service_workers="block")
            context.set_default_timeout(self.timeout)
            context.route("**/*", self._filter)
            context.route_web_socket("**/*", self._filter_socket)
            self.page = context.new_page()
            self.page.on("console", lambda m: m.type == "error" and self._note(f"konsol: {m.text}"))
            self.page.on("pageerror", lambda e: self._note(f"sayfa hatası: {e}"))
            context.on("requestfailed", lambda r: self._note(f"istek başarısız: {r.method} {_bare(r.url)}"))
            context.on("response", lambda r: r.status >= 400 and self._note(
                f"istek {r.status}: {r.request.method} {_bare(r.url)}"))
        except Exception:
            self._pw.stop()
            raise
        return self

    def __exit__(self, *exc):
        self._browser.close()
        self._pw.stop()

    def _note(self, message: str):
        self.problems.append(message.strip().splitlines()[0][:300] if message.strip() else message)

    def _evidence(self) -> str | None:
        text = "\n".join(self.problems)
        for value in sorted(self.entered, key=len, reverse=True):
            text = text.replace(value, "***").replace(quote(value), "***")
        return redact(text)[:4000] or None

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
        if len(value) >= 3:
            self.entered.add(value)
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
        found = self._match(t)
        return found if t.nth is None else found.nth(t.nth)

    def _match(self, t: Target):
        if t.css:
            return self.page.locator(f"css={t.css}")
        if t.role:
            return self.page.get_by_role(t.role, name=t.name, exact=True) if t.name \
                else self.page.get_by_role(t.role)
        if t.label:
            # <label> içine sarılmış listelerde etiket metni seçenekleri de içerir; erişilebilir ad doğrudur.
            return self.page.get_by_label(t.label, exact=True).or_(
                self.page.get_by_role("combobox", name=t.label, exact=True))
        if t.text:
            return self.page.get_by_text(t.text)
        return self.page.get_by_test_id(t.test_id)

    def _check_response(self, step: Step):
        """Tarayıcının çerezleriyle istek atar (ekranda girişten sonra API doğrulanabilir).

        Sayfa süzgecinden geçmediği için adres burada denetlenir; yönlendirme izlenmez.
        """
        if not (step.url.startswith(("http://", "https://")) and self.policy.allows(step.url)):
            raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
        headers = {"Content-Type": "application/json"} if step.body else None
        reply = self.page.context.request.fetch(
            step.url, method=step.method or "GET", data=step.body, headers=headers,
            max_redirects=0, timeout=self.timeout)
        try:  # hata mesajına yanıt içeriği yazılmaz
            expected = step.status or 200
            if reply.status != expected:
                raise AssertionError(f"beklenen durum {expected}, gelen {reply.status}")
            if step.value and step.value not in reply.text():
                raise AssertionError("yanıtta beklenen metin yok")
        finally:
            reply.dispose()

    def _act(self, step: Step, locator):
        if step.action == "fill":
            self._fill(step, locator)
        elif step.action == "click":
            locator.click()
        elif step.action == "hover":
            locator.hover()
        elif step.action == "select":
            locator.select_option(label=step.value)
        elif step.action == "press":
            locator.press(step.value)
        else:
            locator.set_input_files(self._upload_path(step.value))

    def _upload_path(self, name: str) -> Path:
        """Yalnız izinli klasörlerdeki dosya yüklenir: test yazan, sunucudan dosya sızdıramaz."""
        if name.replace("\\", "/").startswith("//"):  # ağ yolu çözülürken bile dışarı bağlanılır
            raise PermissionError("dosya izinli klasörlerde değil (config/tap.yaml file_roots)")
        path = (ROOT / name).resolve()
        if not self.policy.allows(path.as_uri()):
            raise PermissionError("dosya izinli klasörlerde değil (config/tap.yaml file_roots)")
        if not path.is_file():
            raise PermissionError("yüklenecek dosya bulunamadı")
        return path

    def _optional(self, step: Step) -> bool:
        locator = self._find(step.target)
        try:
            locator.wait_for(state="visible", timeout=min(self.timeout, 3000))
        except PlaywrightTimeout:
            return False
        self._act(step, locator)
        return True

    def describe_page(self, url: str) -> str:
        """Sayfanın erişilebilirlik özeti (rol ve adlar)."""
        if not self.policy.allows(url):
            raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
        self.page.goto(url)
        self._check_location()
        return self.page.locator("body").aria_snapshot()[:8000]

    def check(self, steps: list[Step]) -> list[dict]:
        """Kuru koşum: sayfa açılır ve öğeler aranır; hiçbir şey yazılmaz, tıklanmaz, gönderilmez.
        Sayfayı değiştirecek ilk adımdan sonrası doğrulanamaz. Geçti / kaldı kararı değildir."""
        results, unknown = [], False
        for number, step in enumerate(steps, 1):
            what = step.url if step.action == "goto" else step.target.describe() if step.target else step.value or ""
            state = "skipped"
            if not unknown:
                try:
                    if step.action == "goto":
                        if not self.policy.allows(step.url):
                            raise PermissionError("adres izin listesinde değil")
                        self.page.goto(step.url)
                    elif step.action == "assert_url":
                        expect(self.page).to_have_url(re.compile(re.escape(step.value)), timeout=self.timeout)
                    elif step.action == "assert_hidden":
                        expect(self._find(step.target)).to_be_hidden(timeout=self.timeout)
                    elif step.action == "assert_text":
                        expect(self._find(step.target)).to_contain_text(step.value, timeout=self.timeout)
                    elif step.target:
                        expect(self._find(step.target)).to_be_visible(timeout=self.timeout)
                    if step.action not in ("back", "swipe", "assert_response"):
                        self._check_location()
                        state = "found"
                except (Error, AssertionError, PermissionError):
                    state = "skipped" if step.optional else "missing"
            results.append({"number": number, "description": f"{step.action} {what}".strip(), "state": state})
            unknown = unknown or step.action in ("click", "press", "select", "back", "swipe") and not step.optional
        return results

    def _masked(self) -> bytes:
        return self.page.screenshot(mask=[self.page.locator("input, textarea")], mask_color="#8a94a6",
                                    animations="disabled", caret="hide")

    def _compare(self, step: Step) -> str | None:
        name = checks.baseline_name(self.team, self.config_url, self.engine, step.value)
        try:
            note, _, _ = checks.compare_screenshot(self._masked, self.baselines / name, self.tolerance, self.timeout)
        except checks.VisualDifference as exc:
            self.artifacts.mkdir(parents=True, exist_ok=True)
            stem = self.artifacts / f"step-{self._number}"
            stem.with_suffix(".png").write_bytes(exc.marked)  # farklar kırmızı
            stem.with_suffix(".actual.png").write_bytes(exc.actual)
            stem.with_suffix(".baseline").write_text(name, encoding="utf-8")
            self._shot = str(stem.with_suffix(".png"))
            raise
        return note

    def execute(self, number: int, step: Step) -> StepResult:
        # Girilen değer (step.value) hiçbir çıktıya yazılmaz.
        self._number, self._shot, note = number, None, None
        what = (f"{step.method or 'GET'} {step.url}" if step.action == "assert_response" else
                step.url if step.action == "goto" else
                step.target.describe() if step.target else step.value or "")
        description = f"{step.action} {what}".strip()
        healed = None
        try:
            if step.action == "goto":
                if not self.policy.allows(step.url):
                    raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
                self.page.goto(step.url)
                if step.close_popups and (closed := popups.close(self.page)):
                    note = f"{closed} açılır pencere kapatıldı"
            elif step.action == "assert_response":
                self._check_response(step)
            elif step.action == "assert_screenshot":
                note = self._compare(step)
            elif step.action == "assert_accessible":
                checks.accessibility(self.page, step.value)
            elif step.action == "back":
                self.page.go_back()
            elif step.action == "swipe":
                dx, dy = {"up": (0, 1), "down": (0, -1), "left": (1, 0), "right": (-1, 0)}[step.value]
                self.page.mouse.wheel(dx * 600, dy * 600)  # parmak yukarı = sayfa aşağı
            elif step.optional:
                if not self._optional(step):
                    return StepResult(number=number, description=description, passed=True,
                                      error="isteğe bağlı adım atlandı: öğe görünmedi")
            elif step.action in ("fill", "click", "hover", "select", "press", "upload"):
                locator, healed = self._locate(step)
                self._act(step, locator)
            elif step.action == "assert_url":
                expect(self.page).to_have_url(re.compile(re.escape(step.value)), timeout=self.timeout)
            elif step.action == "assert_hidden":
                expect(self._find(step.target)).to_be_hidden(timeout=self.timeout)
            elif step.action == "assert_visible":
                expect(self._find(step.target)).to_be_visible(timeout=self.timeout)
            else:
                expect(self._find(step.target)).to_contain_text(step.value, timeout=self.timeout)
            self._check_location()
        except (Error, AssertionError, PermissionError) as exc:
            # Yalnızca ilk satır: ayrıntılı Playwright günlüğü girilen değeri içerebilir.
            error = redact((str(exc).strip() or type(exc).__name__).splitlines()[0])
            if step.value and step.action not in ("assert_screenshot", "assert_accessible"):
                error = error.replace(step.value, "***")
            return StepResult(number=number, description=description, passed=False,
                              error=error, screenshot=self._shot or self._screenshot(number),
                              evidence=self._evidence(), **self._missing(step))
        return StepResult(number=number, description=description, passed=True, healed=healed, error=note)

    def _missing(self, step: Step) -> dict:
        """Üzerinde işlem yapılacak öğe hiç yoksa öneri için hedef ve maskeli sayfa özeti."""
        if step.action not in ("click", "fill", "hover", "select", "press") or step.optional:
            return {}
        try:
            if self._find(step.target).count():
                return {}
            page = interactive_summary(self.page.locator("body").aria_snapshot(), self.entered)
        except Error:
            return {}
        return {"target": step.target.model_dump(exclude_none=True), "page": page} if page else {}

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

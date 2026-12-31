"""Android ve iOS runner'ı: Appium sunucusuyla W3C WebDriver protokolü üzerinden konuşur."""
import base64
import binascii
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from app.adapters.running.devices import Device
from app.adapters.ops.config import Config
from app.adapters.ops.logs import log, redact, register_secret
from app.domain.model import Step, StepResult, Target

ELEMENT = "element-6066-11e4-a52e-4f735466cecf"
KEYS = {"Enter": "\ue007", "Tab": "\ue004", "Escape": "\ue00c", "Space": " ", "Backspace": "\ue003",
        "Delete": "\ue017", "Home": "\ue011", "End": "\ue010", "PageUp": "\ue00e", "PageDown": "\ue00f",
        "ArrowUp": "\ue013", "ArrowDown": "\ue015", "ArrowLeft": "\ue012", "ArrowRight": "\ue014"}
CLASSES = {
    "android": {"button": "android.widget.Button", "textbox": "android.widget.EditText",
                "checkbox": "android.widget.CheckBox", "switch": "android.widget.Switch",
                "radio": "android.widget.RadioButton", "link": "android.widget.TextView",
                "heading": "android.widget.TextView"},
    "ios": {"button": "XCUIElementTypeButton", "textbox": "XCUIElementTypeTextField",
            "checkbox": "XCUIElementTypeSwitch", "switch": "XCUIElementTypeSwitch",
            "radio": "XCUIElementTypeButton", "link": "XCUIElementTypeLink",
            "heading": "XCUIElementTypeStaticText"},
}


class DriverError(Exception):
    pass


def _java(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _predicate(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def locators(platform: str, t: Target) -> list[tuple[str, str]]:
    """Sırayla denenecek (strateji, değer) çiftleri."""
    android = platform == "android"
    if t.test_id:
        return [("accessibility id", t.test_id)] + ([("id", t.test_id)] if android else [])
    if t.label:
        other = (("-android uiautomator", f"new UiSelector().description({_java(t.label)})") if android
                 else ("-ios predicate string", f"label == {_predicate(t.label)}"))
        return [("accessibility id", t.label), other]
    if t.text:
        if android:
            return [("-android uiautomator", f"new UiSelector().textContains({_java(t.text)})")]
        value = _predicate(t.text)
        return [("-ios predicate string", f"label CONTAINS {value} OR value CONTAINS {value}")]
    kind = CLASSES[platform].get(t.role or "")
    if not kind:
        raise DriverError(f"mobilde desteklenen roller: {', '.join(CLASSES[platform])}")
    if android:
        name = f".text({_java(t.name)})" if t.name else ""
        return [("-android uiautomator", f"new UiSelector().className({_java(kind)}){name}")]
    name = f" AND label == {_predicate(t.name)}" if t.name else ""
    return [("-ios predicate string", f"type == {_predicate(kind)}{name}")]


class MobileRunner:
    def __init__(self, config: Config, artifacts: Path, device: Device):
        self.policy, self.secrets, self.variables = config.policy, config.secrets, config.variables
        self.timeout = config.timeout_ms / 1000
        self.device, self.artifacts = device, artifacts
        self.blocked: list[str] = []
        self.learned: dict[str, dict] = {}  # mobilde yedek bulucu yok

    def __enter__(self):
        caps = dict(self.device.capabilities)
        caps.setdefault("platformName", "Android" if self.device.platform == "android" else "iOS")
        caps.setdefault("appium:automationName",
                        "UiAutomator2" if self.device.platform == "android" else "XCUITest")
        # Uygulama ortama göre değişir; adres yalnız yöneticinin tanımladığı ortam değişkeninden gelir.
        app = self.variables.get(f"{self.device.platform}_app")
        if app:
            caps["appium:app"] = app
        self.app_id = caps.get("appium:appPackage" if self.device.platform == "android"
                               else "appium:bundleId")
        self.http = httpx.Client(base_url=self.device.server, timeout=120, trust_env=False)
        try:
            value = self._call("POST", "/session",
                               {"capabilities": {"alwaysMatch": caps, "firstMatch": [{}]}})
            self.session = f"/session/{value['sessionId']}"
        except Exception:
            self.http.close()
            raise
        return self

    def __exit__(self, *exc):
        try:
            self._call("DELETE", self.session)
        except (DriverError, httpx.HTTPError):
            log.warning("mobile_session_not_closed", extra={"data": {"device": self.device.name}})
        finally:
            self.http.close()

    def _call(self, method: str, path: str, body: dict | None = None):
        reply = self.http.request(method, path, json=body if method == "POST" else None)
        try:
            value = reply.json().get("value")
        except ValueError:
            raise DriverError(f"Appium geçersiz yanıt verdi ({reply.status_code})") from None
        if reply.status_code >= 400:
            message = value.get("error") if isinstance(value, dict) else None
            raise DriverError(f"Appium: {message or reply.status_code}")
        return value

    def _element_call(self, element: str, action: str, body: dict | None = None):
        method = "GET" if body is None else "POST"
        return self._call(method, f"{self.session}/element/{quote(element, safe='')}/{action}", body)

    def _matches(self, t: Target) -> list[str]:
        for using, value in locators(self.device.platform, t):
            found = self._call("POST", f"{self.session}/elements", {"using": using, "value": value})
            if found:
                return [item[ELEMENT] for item in found]
        return []

    def _pick(self, t: Target) -> str | None:
        found = self._matches(t)
        if t.nth is not None:
            return found[t.nth] if t.nth < len(found) else None
        if len(found) > 1:
            raise DriverError(f"{len(found)} öğe eşleşti; daha belirgin hedef veya sıra (nth) verin")
        return found[0] if found else None

    def _wait(self, check, failure: str, timeout: float | None = None):
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        while True:
            result = check()
            if result:
                return result
            if time.monotonic() >= deadline:
                raise DriverError(failure)
            time.sleep(0.25)

    def _visible(self, t: Target) -> str | None:
        element = self._pick(t)
        return element if element and self._element_call(element, "displayed") else None

    def _current_app(self) -> str | None:
        if self.device.platform == "android":
            return self._call("GET", f"{self.session}/appium/device/current_package")
        value = self._call("POST", f"{self.session}/execute/sync",
                           {"script": "mobile: activeAppInfo", "args": []})
        return value.get("bundleId")

    def _fill(self, step: Step, element: str):
        value, is_secret = self.secrets.resolve(step.value, f"mobile/{self.app_id}")
        if is_secret:
            register_secret(value)
            # Sır yalnız izin verilen uygulama öndeyken yazılır.
            if not self.app_id or self._current_app() != self.app_id:
                raise PermissionError("sır yalnız ayarda tanımlı uygulama açıkken yazılabilir")
        self._element_call(element, "clear", {})
        self._element_call(element, "value", {"text": value})

    def _swipe(self, direction: str):
        rect = self._call("GET", f"{self.session}/window/rect")
        x, y, w, h = rect["width"] // 2, rect["height"] // 2, rect["width"] // 3, rect["height"] // 4
        dx, dy = {"up": (0, -h), "down": (0, h), "left": (-w, 0), "right": (w, 0)}[direction]
        moves = [{"type": "pointerMove", "duration": 0, "x": x - dx, "y": y - dy},
                 {"type": "pointerDown", "button": 0},
                 {"type": "pointerMove", "duration": 400, "x": x + dx, "y": y + dy},
                 {"type": "pointerUp", "button": 0}]
        self._call("POST", f"{self.session}/actions", {"actions": [
            {"type": "pointer", "id": "finger", "parameters": {"pointerType": "touch"}, "actions": moves}]})

    def _run(self, step: Step) -> str | None:
        """Adımı uygular; atlandıysa açıklama döner."""
        if step.action == "goto":
            if not self.policy.allows(step.url):
                raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
            self._call("POST", f"{self.session}/url", {"url": step.url})
        elif step.action == "back":
            self._call("POST", f"{self.session}/back", {})
        elif step.action == "swipe":
            self._swipe(step.value)
        elif step.action == "assert_hidden":
            self._wait(lambda: not any(self._element_call(e, "displayed")
                                       for e in self._matches(step.target)), "öğe hâlâ görünüyor")
        elif step.optional:
            try:
                element = self._wait(lambda: self._visible(step.target), "yok", min(self.timeout, 3))
            except DriverError:
                return "isteğe bağlı adım atlandı: öğe görünmedi"
            self._element_call(element, "click", {})
        else:
            element = self._wait(lambda: self._visible(step.target), "öğe bulunamadı veya görünmüyor")
            if step.action == "click":
                self._element_call(element, "click", {})
            elif step.action == "fill":
                self._fill(step, element)
            elif step.action == "press":
                self._element_call(element, "value", {"text": KEYS[step.value]})
            elif step.action == "assert_exact_text":
                self._wait(lambda: " ".join((self._element_call(element, "text") or "").split())
                           == " ".join(step.value.split()), "metin birebir aynı değil")
            elif step.action == "assert_text":
                self._wait(lambda: step.value in (self._element_call(element, "text") or ""),
                           "beklenen metin yok")
        return None

    def execute(self, number: int, step: Step) -> StepResult:
        what = (step.url if step.action == "goto" else
                step.target.describe() if step.target else step.value or "")
        description = f"{step.action} {what}".strip()
        try:
            note = self._run(step)
        except (DriverError, PermissionError, httpx.HTTPError) as exc:
            error = redact((str(exc).strip() or type(exc).__name__).splitlines()[0])
            if step.value and step.action == "fill":
                error = error.replace(step.value, "***")
            return StepResult(number=number, description=description, passed=False, error=error,
                              screenshot=self._screenshot(number))
        return StepResult(number=number, description=description, passed=True, error=note)

    def _screenshot(self, number: int) -> str | None:
        if not self.device.screenshots:
            return None
        try:
            image = base64.b64decode(self._call("GET", f"{self.session}/screenshot"), validate=True)
        except (DriverError, httpx.HTTPError, binascii.Error, TypeError):
            return None
        self.artifacts.mkdir(parents=True, exist_ok=True)
        path = self.artifacts / f"step-{number}.png"
        path.write_bytes(image)
        return str(path)

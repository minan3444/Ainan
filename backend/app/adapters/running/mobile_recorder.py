"""Mobil kayıt: cihaz ekranına tıklanan noktadaki öğeyi bulur, adımı cihazda uygular ve kaydeder.

Her adım koşumla aynı runner'dan geçer; yalnız başarılı olan kaydedilir, böylece senaryo koşulabilir.
"""
import re
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from app.adapters.running import devices
from app.adapters.running.devices import Device
from app.adapters.ops.config import Config
from app.adapters.running.runners.mobile import CLASSES, DriverError, MobileRunner
from app.domain.model import Step

BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")


@dataclass(frozen=True)
class Element:
    box: tuple[int, int, int, int]
    kind: str
    test_id: str
    text: str
    secure: bool

    def contains(self, x: float, y: float) -> bool:
        return self.box[0] <= x <= self.box[2] and self.box[1] <= y <= self.box[3]

    @property
    def area(self) -> int:
        return (self.box[2] - self.box[0]) * (self.box[3] - self.box[1])


def elements(source: str, platform: str) -> list[Element]:
    """Appium sayfa kaynağı (XML) -> görünen öğeler, belge sırasıyla."""
    if "<!DOCTYPE" in source or "<!ENTITY" in source:
        raise DriverError("geçersiz sayfa kaynağı")
    found = []
    for node in ElementTree.fromstring(source.encode()).iter():
        get = node.attrib.get
        if platform == "android":
            match = BOUNDS.fullmatch(get("bounds", ""))
            if not match:
                continue
            box = tuple(int(v) for v in match.groups())
            item = Element(box, get("class", node.tag), get("content-desc") or get("resource-id") or "",
                           get("text", ""), get("password") == "true")
        else:
            try:
                x, y, w, h = (int(float(node.attrib[k])) for k in ("x", "y", "width", "height"))
            except (KeyError, ValueError):
                continue
            if get("visible") == "false":
                continue
            item = Element((x, y, x + w, y + h), get("type", node.tag), get("name", ""),
                           get("value") or get("label") or "", get("type") == "XCUIElementTypeSecureTextField")
        if item.area > 0:
            found.append(item)
    return found


def target_at(items: list[Element], platform: str, x: float, y: float) -> tuple[dict, Element]:
    """Noktadaki en küçük, tanımlanabilen öğe ve ona ait hedef."""
    roles = {}
    for role, kind in CLASSES[platform].items():
        roles.setdefault(kind, role)
    under = sorted((e for e in items if e.contains(x, y)), key=lambda e: e.area)
    for element in under:
        if element.test_id:
            target, same = {"test_id": element.test_id}, [e for e in items if e.test_id == element.test_id]
        elif element.text and not element.secure and len(element.text) <= 80:
            target, same = {"text": element.text}, [e for e in items if element.text in e.text]
        elif element.kind in roles:
            target, same = {"role": roles[element.kind]}, [e for e in items if e.kind == element.kind]
        else:
            continue
        if len(same) > 1:
            target["nth"] = next(i for i, e in enumerate(same) if e is element)
        return target, element
    raise DriverError("bu noktada tanımlanabilen bir öğe yok")


class MobileRecording:
    """Bir cihazı kayıt süresince ayırır. close() çağrılana kadar başka koşum o cihazı alamaz."""

    def __init__(self, config: Config, device: Device, work_dir: Path):
        self.platform, self.secrets = device.platform, config.secrets
        self.steps: list[dict] = []
        self._lease = devices.lease((device,), device.platform, wait=0)
        self._lease.__enter__()
        try:
            self.runner = MobileRunner(config, work_dir, device).__enter__()
        except Exception:
            self._lease.__exit__(None, None, None)
            raise

    def close(self):
        try:
            self.runner.__exit__(None, None, None)
        finally:
            self._lease.__exit__(None, None, None)

    def _get(self, path: str):
        return self.runner._call("GET", f"{self.runner.session}/{path}")

    def screenshot(self) -> str:
        return self._get("screenshot")  # base64 PNG

    def _point(self, x: float, y: float) -> tuple[dict, Element]:
        """x, y: görüntü üzerindeki oran (0..1); iOS'ta ekran noktası ile piksel farklıdır."""
        size = self._get("window/rect")
        return target_at(elements(self._get("source"), self.platform), self.platform,
                         x * size["width"], y * size["height"])

    def act(self, kind: str, x: float = 0, y: float = 0, value: str = "", secret: str = "") -> dict:
        optional = False
        if kind in ("tap", "assert", "type"):
            target, element = self._point(x, y)
        if kind == "tap":
            step = {"action": "click", "target": target}
        elif kind == "assert":
            step = ({"action": "assert_text", "target": target, "value": value} if value
                    else {"action": "assert_visible", "target": target})
        elif kind == "type":
            if element.secure and not secret:
                raise DriverError("parola alanı: değeri yazmayın, tanımlı bir sır seçin")
            if secret and secret not in self.secrets.bindings:
                raise DriverError("böyle bir sır tanımlı değil (config/tap.yaml secrets)")
            if "{{" in value:
                raise DriverError("değerde {{ }} kullanılamaz")
            step = {"action": "fill", "target": target,
                    "value": f"{{{{secret:{secret}}}}}" if secret else value}
        elif kind == "swipe":
            step = {"action": "swipe", "value": value}
        elif kind == "back":
            step = {"action": "back"}
        else:
            raise DriverError("bilinmeyen kayıt işlemi")
        result = self.runner.execute(len(self.steps) + 1, Step.model_validate({**step, "optional": optional}))
        if not result.passed:
            raise DriverError(result.error)
        self.steps.append(step)
        return step

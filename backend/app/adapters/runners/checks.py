"""Sayfa denetimleri: görüntü karşılaştırma ve erişilebilirlik (axe-core). İkisi de kural tabanlıdır."""
import hashlib
import io
import re
import time
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import Error

AXE = Path(__file__).parent / "vendor" / "axe.min.js"  # axe-core 4.10.2, MPL-2.0
IMPACTS = ("minor", "moderate", "serious", "critical")
PIXEL_TOLERANCE = 16  # kenar yumuşatma gibi gözle görülmeyen farklar
_BASELINE = re.compile(r"\d+/[0-9a-f]{32}\.png")


def baseline_name(team: int, *parts: str) -> str:
    """Referans görüntü ekibe, adrese, tarayıcıya ve ada göre ayrılır."""
    return f"{int(team)}/{hashlib.sha256('|'.join(parts).encode()).hexdigest()[:32]}.png"


def difference(expected: bytes, actual: bytes) -> tuple[float, bytes | None]:
    """(farklı piksel yüzdesi, farkları kırmızıyla gösteren görüntü)."""
    old, new = (Image.open(io.BytesIO(b)).convert("RGB") for b in (expected, actual))
    if old.size != new.size:
        return 100.0, None
    bands = ImageChops.difference(old, new).split()
    delta = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2])
    mask = delta.point(lambda v: 255 if v > PIXEL_TOLERANCE else 0)
    percent = 100 * mask.histogram()[255] / (new.width * new.height)
    if not percent:
        return 0.0, None
    marked = io.BytesIO()
    Image.composite(Image.new("RGB", new.size, (230, 0, 60)), new, mask).save(marked, "PNG")
    return percent, marked.getvalue()


def compare_screenshot(take, baseline: Path, tolerance: float, timeout_ms: int) -> tuple[str | None, bytes, bytes]:
    """(bilgi notu, son görüntü, fark görüntüsü). Fark varsa AssertionError.

    Referans yoksa oluşturulur. Sayfa oturana kadar süre dolana dek yeniden bakılır.
    """
    actual = take()
    if not baseline.is_file():
        baseline.parent.mkdir(parents=True, exist_ok=True)
        baseline.write_bytes(actual)
        return "referans görüntü oluşturuldu (karşılaştırma yapılmadı)", actual, b""
    expected, deadline = baseline.read_bytes(), time.monotonic() + timeout_ms / 1000
    while True:
        percent, marked = difference(expected, actual)
        if percent <= tolerance:
            return None, actual, b""
        if time.monotonic() > deadline:
            raise VisualDifference(f"görüntü referanstan farklı: %{percent:.2f}", actual, marked or actual)
        time.sleep(0.25)
        actual = take()


class VisualDifference(AssertionError):
    def __init__(self, message: str, actual: bytes, marked: bytes):
        super().__init__(message)
        self.actual, self.marked = actual, marked


def approve(artifacts: Path, baselines: Path, job: str, number: int) -> None:
    """Koşumdaki yeni görünümü referans yapar."""
    note, actual = (artifacts / job / f"step-{number}.{kind}" for kind in ("baseline", "actual.png"))
    name = note.read_text(encoding="utf-8") if note.is_file() and actual.is_file() else ""
    if not _BASELINE.fullmatch(name):
        raise LookupError("bu adımda onaylanacak görüntü yok (uzak makine koşumlarında referans o makinededir)")
    (baselines / name).write_bytes(actual.read_bytes())


def accessibility(page, level: str) -> None:
    """Seçilen düzeyde veya daha ağır ihlal varsa AssertionError. Yalnız kural adları raporlanır."""
    if level not in IMPACTS:
        raise AssertionError(f"düzey şunlardan biri olmalı: {', '.join(IMPACTS)}")
    try:
        page.evaluate("() => {" + AXE.read_text(encoding="utf-8") + "\n}")
        found = page.evaluate("async () => (await axe.run(document, {resultTypes: ['violations']}))"
                              ".violations.map(v => [v.id, v.impact, v.nodes.length])")
    except Error:
        raise AssertionError("erişilebilirlik denetimi çalıştırılamadı") from None
    bad = [f"{rule} ({impact}, {count} öğe)" for rule, impact, count in found
           if impact in IMPACTS[IMPACTS.index(level):]]
    if bad:
        raise AssertionError("erişilebilirlik ihlali: " + "; ".join(bad[:10]))

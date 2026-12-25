"""Açılıp kapatılabilen özellikler, paketler ve her özelliğin kapattığı API yolları."""
import re

FEATURES = ("ai", "recording", "pipeline", "mobile")
PACKAGES = {"core": (), "pro": ("ai", "recording", "pipeline"), "enterprise": FEATURES}
PATHS = {
    "ai": re.compile(r"^/api/(drafts(/scenarios)?$|settings/ai|proposals|runs/[^/]+/(explanation|steps/\d+/proposal))"),
    "recording": re.compile(r"^/api/(agent/)?recordings"),
    "pipeline": re.compile(r"^/api/(pipeline|mcp$)"),
    "mobile": re.compile(r"^/api/devices"),
}


def blocked(path: str, enabled: frozenset[str]) -> str | None:
    """Yol kapalı bir özelliğe aitse adını döner."""
    return next((name for name, pattern in PATHS.items() if name not in enabled and pattern.match(path)), None)

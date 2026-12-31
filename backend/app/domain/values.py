"""Test dosyasındaki {{değişken}} ve {{secret:ad}} ifadeleri."""
import re
from collections.abc import Mapping

VARIABLE = re.compile(r"\{\{\s*([A-Za-z_]\w*)\s*\}\}")
SECRET = re.compile(r"\{\{\s*secret:([A-Za-z_]\w*)\s*\}\}")


def render(data, variables: Mapping[str, str]):
    """Değişkenleri yerine koyar. Sır ifadeleri koşum anına kadar olduğu gibi kalır."""
    if isinstance(data, dict):
        return {k: render(v, variables) for k, v in data.items()}
    if isinstance(data, list):
        return [render(v, variables) for v in data]
    if not isinstance(data, str):
        return data

    def replace(match):
        if match[1] not in variables:
            raise ValueError(f"tanımsız değişken: {match[1]}")
        return str(variables[match[1]])

    return VARIABLE.sub(replace, data)


class Secrets:
    """Sır, yalnızca kendisi için izin verilen sitede açılır."""

    def __init__(self, bindings: Mapping[str, list[str]], environ: Mapping[str, str]):
        self.bindings, self.environ = bindings, environ

    def alias(self, name: str, target: str) -> "Secrets":
        """name, target sırrının yerine geçer; site izinleri target'ınkidir."""
        value = self.environ.get(f"TAP_SECRET_{target.upper()}", "")
        return Secrets({**self.bindings, name: self.bindings.get(target, [])},
                       {**self.environ, f"TAP_SECRET_{name.upper()}": value})

    def resolve(self, value: str, site: str) -> tuple[str, bool]:
        """(gerçek değer, sır mı?) döner. site: "host", "host:port" veya "file"."""
        match = SECRET.fullmatch(value)
        if not match:
            if SECRET.search(value):
                raise PermissionError("sır ifadesi değerin tamamı olmalı")
            return value, False
        name = match[1]
        allowed = self.bindings.get(name, [])
        if site not in allowed and site.split(":")[0] not in allowed:
            raise PermissionError(f"'{name}' sırrının bu sitede kullanımına izin yok")
        secret = self.environ.get(f"TAP_SECRET_{name.upper()}")
        if not secret:
            raise PermissionError(f"'{name}' sırrı tanımlı değil (TAP_SECRET_{name.upper()})")
        return secret, True

MAX_TESTS = 10_000  # bir set, koşum veya silme isteğindeki en çok test

# Seçilebilen markalı tarayıcılar (Playwright "channel" adları)
CHANNELS = ("chrome", "msedge")


def row_name(index: int | None, label: str | None) -> int | str | None:
    """Veri satırının ekranda görünen adı: "2" ya da "2 · bakiyesi eksi müşteri"."""
    if index is None:
        return None
    return f"{index + 1} · {label}" if label else index + 1

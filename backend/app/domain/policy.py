"""Hangi adrese gidilebilir? Varsayılan: hiçbiri."""
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname


class UrlPolicy:
    def __init__(self, allowed_hosts: list[str], file_roots: list[Path]):
        self.hosts = {h.lower() for h in allowed_hosts}
        self.roots = [Path(r).resolve() for r in file_roots]

    def allows(self, url: str) -> bool:
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError:
            return False
        if parts.scheme == "file":
            if parts.netloc:  # ağ paylaşımı (\\sunucu\klasör)
                return False
            path = Path(url2pathname(parts.path)).resolve()
            return any(path.is_relative_to(root) for root in self.roots)
        if parts.scheme not in ("http", "https", "ws", "wss"):
            return False
        if parts.username or parts.password or not parts.hostname:
            return False
        host = parts.hostname.lower()
        return host in self.hosts or f"{host}:{port}" in self.hosts


class LivePolicy(UrlPolicy):
    """Dosyadaki liste + arayüzden eklenenler; ekleme ve silme yeniden başlatma istemez."""
    def __init__(self, base: UrlPolicy, extra):
        self.base_hosts, self.roots, self.extra = base.hosts, base.roots, extra

    @property
    def hosts(self) -> set[str]:
        return self.base_hosts | self.extra()

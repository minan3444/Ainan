"""İstek sınırları: gövde boyutu ve giriş denemesi (bellekte, tek süreç)."""
import threading
import time
from collections import defaultdict, deque

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

WINDOW_SECONDS = 300
PER_USER, PER_ADDRESS = 10, 100  # pencere başına başarısız deneme


class LoginThrottle:
    def __init__(self, clock=time.monotonic):
        self._failures: dict[str, deque] = defaultdict(deque)
        self._lock, self._clock = threading.Lock(), clock

    def _recent(self, key: str) -> int:
        failures, limit = self._failures.get(key), self._clock() - WINDOW_SECONDS
        while failures and failures[0] < limit:
            failures.popleft()
        if failures is not None and not failures:
            del self._failures[key]
        return len(failures or ())

    def blocked(self, username: str, address: str) -> bool:
        with self._lock:
            return (self._recent(f"u:{username.lower()}") >= PER_USER
                    or self._recent(f"a:{address}") >= PER_ADDRESS)

    def failed(self, username: str, address: str) -> None:
        with self._lock:
            for key in (f"u:{username.lower()}", f"a:{address}"):
                self._failures[key].append(self._clock())


AGENT_BYTES = 10_000_000  # uzak makine ekran görüntüsü gönderir (anahtarla)
TOO_LARGE = "istek çok büyük"


class BodyLimit:
    """Büyük gövde belleğe alınmadan reddedilir; boyutunu bildirmeyen istekte okurken sayılır."""

    def __init__(self, app, limit: int):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = max(self.limit, AGENT_BYTES) if scope["path"].startswith("/api/agent/") else self.limit
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            return await JSONResponse({"detail": TOO_LARGE}, status_code=413)(scope, receive, send)
        read = 0

        async def counted():
            nonlocal read
            message = await receive()
            read += len(message.get("body", b""))
            if read > limit:
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)

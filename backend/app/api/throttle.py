"""Giriş denemesi sınırı (bellekte, tek süreç): parola tahmini ve dizin yükünü yavaşlatır."""
import threading
import time
from collections import defaultdict, deque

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

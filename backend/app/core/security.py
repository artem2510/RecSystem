"""Паролі (bcrypt), JWT-токени, обмеження частоти запитів і захисні HTTP-заголовки (NFR-05, OWASP)."""
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings

# Хеш-заглушка: вхід з неіснуючим email триває стільки ж, тож наявність акаунта не видно за часом відповіді
_DUMMY_HASH = bcrypt.hashpw(b"-", bcrypt.gensalt(rounds=12)).decode()

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    matches = bcrypt.checkpw(password.encode()[:72], (password_hash or _DUMMY_HASH).encode())
    return matches and password_hash is not None


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expire}, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


class SlidingWindowLimiter:
    """Обмеження кількості подій на ключ у ковзному вікні (пам'ять процесу, O(1) амортизовано)."""

    MAX_KEYS = 10_000

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit, self.window, self._clock = limit, window, clock
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def retry_after(self, key: str) -> int:
        """0, якщо подію дозволено, інакше — скільки секунд чекати."""
        with self._lock:
            q = self._trimmed(key)
            return 0 if len(q) < self.limit else max(1, int(q[0] + self.window - self._clock()))

    def hit(self, key: str) -> None:
        with self._lock:
            if len(self._events) > self.MAX_KEYS:
                for k in list(self._events):
                    if not self._trimmed(k):
                        del self._events[k]
            self._trimmed(key).append(self._clock())

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def _trimmed(self, key: str) -> deque[float]:
        q, now = self._events[key], self._clock()
        while q and q[0] <= now - self.window:
            q.popleft()
        return q

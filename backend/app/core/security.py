"""Паролі (bcrypt), JWT-токени, обмеження частоти запитів і захисні HTTP-заголовки (NFR-05, OWASP)."""
import base64
import hashlib
import re
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings

# ---------------------------------------------------------------- паролі
#
# Політика за NIST SP 800-63B-4 (2025) для пароля як єдиного фактора входу: щонайменше 15 символів
# (кожен символ Unicode рахується як один), довгі паролі й парольні фрази дозволені, вимог «великі
# літери + цифри + спецсимволи» немає, а поширені й передбачувані паролі відхиляються.

PASSWORD_MIN_LENGTH = 15
PASSWORD_MAX_LENGTH = 128
# Поширені довгі паролі (короткі відсікає мінімальна довжина); порівнюється пароль цілком
COMMON_PASSWORDS = frozenset({
    "passwordpassword", "password1234567", "password12345678", "123456789012345", "1234567890123456",
    "qwertyuiopasdfg", "qwertyuiopasdfgh", "qwertyuiop12345", "1q2w3e4r5t6y7u8", "1qaz2wsx3edc4rfv",
    "iloveyou12345678", "letmeinletmein", "letmeinletmein1", "administrator123", "welcome123456789",
    "йцукенгшщзхїфів", "пароль123456789", "парольпароль123",
})
CONTEXT_WORDS = ("rakurs", "ракурс", "password", "пароль")
_SEQUENCES = ("0123456789", "abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfghjklzxcvbnm",
              "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя", "йцукенгшщзхїфівапролджєячсмитьбю")

# Префікс нової схеми: bcrypt від SHA-256 пароля. Сам bcrypt враховує лише перші 72 байти, а кириличний
# символ займає 2 байти, тому без попереднього хешування довга парольна фраза обрізалася б.
_PREHASH = "sha256$"


def password_problem(password: str, email: str = "", name: str = "") -> str | None:
    """Причина, з якої пароль не можна прийняти, або ``None``."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return (f"Пароль має містити щонайменше {PASSWORD_MIN_LENGTH} символів. "
                "Зручно взяти кілька слів, наприклад фразу")
    if len(password) > PASSWORD_MAX_LENGTH:
        return f"Пароль має містити не більше {PASSWORD_MAX_LENGTH} символів"
    low = password.lower()
    if low in COMMON_PASSWORDS or len(set(low)) <= 2:
        return "Цей пароль надто поширений або простий"
    compact = re.sub(r"[\W_]", "", low)
    cycles = [seq * 2 for seq in _SEQUENCES]
    if len(compact) >= PASSWORD_MIN_LENGTH - 3 and any(compact in c or compact in c[::-1] for c in cycles):
        return "Пароль не має бути послідовністю символів"
    context = list(CONTEXT_WORDS) + [x for x in (email.split("@")[0].lower(), name.lower()) if len(x) >= 4]
    if any(w in low for w in context):
        return "Пароль не має містити email, ім'я, назву сервісу чи слово «пароль»"
    return None


def _prehash(password: str) -> bytes:
    return base64.b64encode(hashlib.sha256(password.encode()).digest())


# Хеш-заглушка: вхід з неіснуючим email триває стільки ж, тож наявність акаунта не видно за часом відповіді
_DUMMY_HASH = _PREHASH + bcrypt.hashpw(b"-", bcrypt.gensalt(rounds=12)).decode()

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def hash_password(password: str) -> str:
    return _PREHASH + bcrypt.hashpw(_prehash(password), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    """Перевіряє обидві схеми: нову (з SHA-256) і попередню (bcrypt від перших 72 байтів пароля)."""
    stored = password_hash or _DUMMY_HASH
    if stored.startswith(_PREHASH):
        matches = bcrypt.checkpw(_prehash(password), stored[len(_PREHASH):].encode())
    else:
        matches = bcrypt.checkpw(password.encode()[:72], stored.encode())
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

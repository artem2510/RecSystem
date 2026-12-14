"""Безпека: паролі, JWT, обмеження спроб, секрети, заголовки, персональні дані."""
import asyncio
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from pydantic import ValidationError

from app.core import security
from app.core.config import Settings, settings
from app.core.middleware import ConcurrencyLimitMiddleware
from app.core.security import SlidingWindowLimiter
from tests.conftest import API, PASSWORD


class FakeClock:
    """Stub годинника: тест сам керує часом, без реального очікування."""
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_limiter_blocks_and_recovers_after_window():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=3, window=60, clock=clock)
    for _ in range(3):
        assert limiter.retry_after("k") == 0
        limiter.hit("k")
    assert limiter.retry_after("k") == 60
    assert limiter.retry_after("other") == 0
    clock.now = 61
    assert limiter.retry_after("k") == 0


def test_limiter_reset_and_memory_bound():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window=10, clock=clock)
    limiter.hit("a")
    limiter.reset("a")
    assert limiter.retry_after("a") == 0
    limiter.MAX_KEYS = 5
    for i in range(6):
        limiter.hit(f"k{i}")
    clock.now = 100
    limiter.hit("fresh")
    assert set(limiter._events) == {"fresh"}  # прострочені ключі прибрано


def test_long_passphrase_is_not_truncated():
    """bcrypt враховує лише 72 байти; завдяки попередньому SHA-256 різниця після них теж має значення."""
    from app.core.security import hash_password, verify_password
    phrase = "дуже довга парольна фраза українською мовою " * 3
    h = hash_password(phrase)
    assert verify_password(phrase, h) and not verify_password(phrase[:-1], h)


def test_legacy_hashes_still_verify():
    import bcrypt

    from app.core.security import verify_password
    legacy = bcrypt.hashpw(b"old-password", bcrypt.gensalt(rounds=4)).decode()
    assert verify_password("old-password", legacy) and not verify_password("other", legacy)


def test_password_hash_roundtrip():
    h = security.hash_password("пароль-123")
    assert h != "пароль-123"
    assert security.verify_password("пароль-123", h)
    assert not security.verify_password("інший", h)
    assert not security.verify_password("-", None)  # хеш-заглушка ніколи не дає доступу


def test_token_rejects_forgery_and_expiry():
    assert security.decode_access_token(security.create_access_token(7)) == 7
    forged = jwt.encode({"sub": "7"}, "x" * 40, algorithm="HS256")
    expired = jwt.encode({"sub": "7", "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
                         settings.SECRET_KEY, algorithm="HS256")
    assert security.decode_access_token(forged) is None
    assert security.decode_access_token(expired) is None


def test_production_requires_strong_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ENVIRONMENT="production", SECRET_KEY="short")
    a = Settings(_env_file=None, ENVIRONMENT="development", SECRET_KEY="")
    b = Settings(_env_file=None, ENVIRONMENT="development", SECRET_KEY="")
    assert len(a.SECRET_KEY) >= 32 and a.SECRET_KEY != b.SECRET_KEY


def test_login_is_throttled(client, new_user):
    user, _ = new_user
    codes = [client.post(f"{API}/auth/login", json={"email": user["email"], "password": "wrong"}).status_code
             for _ in range(settings.LOGIN_MAX_FAILURES + 1)]
    assert codes == [401] * settings.LOGIN_MAX_FAILURES + [429]
    blocked = client.post(f"{API}/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0


def test_security_headers_and_weak_password(client):
    headers = client.get("/health").headers
    assert headers["X-Content-Type-Options"] == "nosniff" and headers["X-Frame-Options"] == "DENY"

    def register(password, email="w@example.com", name="W"):
        return client.post(f"{API}/auth/register", json={"email": email, "password": password, "display_name": name})
    for weak in ("123", "short-pass-14c", "123456789012345", "aaaaaaaaaaaaaaaa", "мій ракурс на вечір"):
        assert register(weak).status_code == 422, weak
    r = register("ivan.petrenko-the-best", email="ivan.petrenko@example.com")
    assert r.status_code == 422 and "email" in r.json()["detail"][0]["msg"]


def test_export_and_delete_account(client, new_user):
    user, headers = new_user
    client.post(f"{API}/ratings", json={"movie_id": 1, "rating_value": 4}, headers=headers)
    data = client.get(f"{API}/auth/me/export", headers=headers).json()
    assert data["profile"]["email"] == user["email"]
    assert data["ratings"][0]["movie_id"] == 1 and "password_hash" not in str(data)

    assert client.post(f"{API}/auth/me/delete", json={"password": "wrong"}, headers=headers).status_code == 403
    assert client.post(f"{API}/auth/me/delete", json={"password": PASSWORD}, headers=headers).status_code == 204
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401
    login = client.post(f"{API}/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert login.status_code == 401


def test_concurrency_never_exceeds_limit():
    """Регресія: без обмеження сервер блокувався, щойно запитів ставало більше, ніж з'єднань з БД."""
    active, peak = 0, 0

    async def app(scope, receive, send):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.001)
        active -= 1

    async def burst():
        limited = ConcurrencyLimitMiddleware(app, limit=4)
        await asyncio.gather(*(limited({"type": "http"}, None, None) for _ in range(40)))
    asyncio.run(burst())
    assert peak == 4
    assert settings.DB_POOL_SIZE <= 40  # не більше, ніж потоків у пулі AnyIO

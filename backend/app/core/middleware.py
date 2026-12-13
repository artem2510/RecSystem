"""Проміжні обробники ASGI: захисні заголовки та обмеження паралельних запитів."""
import asyncio

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.security import SECURITY_HEADERS


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)
        await self.app(scope, receive, with_headers)


class ConcurrencyLimitMiddleware:
    """Одночасно обробляється не більше ``limit`` запитів, решта чекає в черзі циклу подій.

    Запит утримує з'єднання з БД від авторизації до завершення відповіді. Якщо впустити
    запитів більше, ніж з'єднань у пулі, усі потоки заблокуються в очікуванні з'єднання, а
    запити, що їх тримають, не отримають потоку, щоб завершитися, — взаємне блокування,
    виявлене сценарієм Stress. Тому межа не перевищує розмір пулу."""

    def __init__(self, app: ASGIApp, limit: int):
        self.app = app
        self._slots = asyncio.Semaphore(limit)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        async with self._slots:
            await self.app(scope, receive, send)

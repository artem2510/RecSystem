"""Конфігурація застосунку: значення за замовчуванням, перевизначаються змінними середовища та backend/.env."""
import logging
import secrets
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
MIN_SECRET_LENGTH = 32

log = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    PROJECT_NAME: str = "Ракурс — рекомендаційна система"
    API_PREFIX: str = "/api/v1"
    ENVIRONMENT: Literal["development", "production"] = "development"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'rakurs.db').as_posix()}"

    # Розмір пулу з'єднань; одночасно обробляється не більше запитів, ніж є з'єднань
    DB_POOL_SIZE: int = 20

    SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    # Захист від перебору паролів: невдалих спроб на пару «IP + email» та реєстрацій з однієї IP за вікно
    LOGIN_MAX_FAILURES: int = 5
    REGISTER_MAX_PER_WINDOW: int = 10
    RATE_WINDOW_SECONDS: int = 300

    # Обліковий запис адміністратора створюється при старті, якщо задано обидві змінні
    ADMIN_EMAIL: str | None = None
    ADMIN_PASSWORD: str | None = None

    # sandbox — тестова оплата без реальних коштів; none — продаж підписок вимкнено
    PAYMENT_PROVIDER: Literal["sandbox", "none"] = "sandbox"

    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    ARTIFACTS_DIR: Path = BACKEND_DIR / "data" / "artifacts"
    SBERT_MODEL_DIR: Path = BACKEND_DIR / "data" / "models" / "paraphrase-multilingual-MiniLM-L12-v2"
    SBERT_ENABLED: bool = True

    # Перенавчання CF-моделі після накопичення нових оцінок користувачів
    RETRAIN_EVERY_N_RATINGS: int = 25

    # Ключ TMDB: збір метаданих (pipeline.fetch_tmdb) і блок «Де подивитися» на сторінці фільму
    TMDB_API_KEY: str | None = None
    WATCH_TIMEOUT_SECONDS: float = 5.0

    @model_validator(mode="after")
    def _require_secret(self) -> "Settings":
        """Ключ підпису JWT ніколи не береться з коду: у production він обов'язковий,
        у режимі розробки генерується випадково на час роботи процесу."""
        if len(self.SECRET_KEY) >= MIN_SECRET_LENGTH:
            return self
        if self.ENVIRONMENT == "production":
            raise ValueError(f"SECRET_KEY має містити щонайменше {MIN_SECRET_LENGTH} символи")
        log.warning("SECRET_KEY не задано: створено тимчасовий ключ, після перезапуску доведеться увійти знову")
        self.SECRET_KEY = secrets.token_urlsafe(48)
        return self


settings = Settings()

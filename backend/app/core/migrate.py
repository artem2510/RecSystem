"""Приведення схеми БД до актуальної ревізії Alembic."""
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.core.config import BACKEND_DIR
from app.core.database import engine

BASELINE = "0001"


def alembic_config() -> Config:
    return Config(str(BACKEND_DIR / "alembic.ini"))


def upgrade_schema() -> None:
    """Порожня БД створюється з нуля; база, створена до появи міграцій, позначається
    базовою ревізією й оновлюється без втрати даних."""
    tables = set(inspect(engine).get_table_names())
    if "user" in tables and "alembic_version" not in tables:
        command.stamp(alembic_config(), BASELINE)
    command.upgrade(alembic_config(), "head")

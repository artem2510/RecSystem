"""Середовище Alembic: метадані ORM та підключення застосунку."""
from alembic import context

from app import models  # noqa: F401 — реєструє таблиці в Base.metadata
from app.core.database import Base, engine

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
    connection.commit()

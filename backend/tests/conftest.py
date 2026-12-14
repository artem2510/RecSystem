"""Спільні фікстури.

Інтеграційні тести працюють на тимчасовій копії робочої БД, тож не змінюють
data/rakurs.db. SBERT вимкнено, щоб тести виконувалися за секунди; його логіку
перевіряють модульні тести з підставними моделями (test_sbert.py).
"""
import os
import secrets
import shutil
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

API = "/api/v1"
ADMIN_EMAIL, ADMIN_PASSWORD = "admin-test@rakurs.app", secrets.token_urlsafe(16)
PASSWORD = "sinii-kit-na-dakhu-1"

_tmp = Path(tempfile.mkdtemp(prefix="rakurs-test-"))
_src = BACKEND / "data" / "rakurs.db"
if _src.exists():  # backup коректно копіює й зміни, що ще лежать у WAL
    with sqlite3.connect(_src) as src, sqlite3.connect(_tmp / "test.db") as dst:
        src.backup(dst)
    src.close()
    dst.close()
os.environ.update({
    "DATABASE_URL": f"sqlite:///{(_tmp / 'test.db').as_posix()}", "SBERT_ENABLED": "false",
    "ENVIRONMENT": "development", "SECRET_KEY": secrets.token_urlsafe(48), "PAYMENT_PROVIDER": "sandbox",
    "ADMIN_EMAIL": ADMIN_EMAIL, "ADMIN_PASSWORD": ADMIN_PASSWORD, "REGISTER_MAX_PER_WINDOW": "1000",
    "TMDB_API_KEY": "",  # тести не звертаються до мережі
})

HAS_DATA = _src.exists() and (BACKEND / "data" / "artifacts" / "features.npz").exists()
needs_data = pytest.mark.skipif(not HAS_DATA, reason="потрібні дані: виконайте pipeline (див. README)")


@pytest.fixture(scope="session")
def client():
    if not HAS_DATA:
        pytest.skip("потрібні дані pipeline")
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c


def _login(client, email: str, password: str) -> dict:
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def demo_headers(client):
    return _login(client, "demo@rakurs.app", "kino-vechir-2026")


@pytest.fixture(scope="session")
def admin_headers(client):
    return _login(client, ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture
def new_user(client):
    """Щойно зареєстрований користувач: (профіль, заголовки авторизації)."""
    r = client.post(f"{API}/auth/register", json={
        "email": f"u{uuid.uuid4().hex[:10]}@example.com", "password": PASSWORD, "display_name": "Тест"})
    assert r.status_code == 201, r.text
    return r.json()["user"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def pytest_sessionfinish(session, exitstatus):
    if "app.core.database" in sys.modules:
        sys.modules["app.core.database"].engine.dispose()
    shutil.rmtree(_tmp, ignore_errors=True)

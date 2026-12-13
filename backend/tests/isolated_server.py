"""API на тимчасовій копії БД — для наскрізних і навантажувальних тестів.

Робоча база не змінюється; копія видаляється після зупинки сервера.

    python -m tests.isolated_server --port 8100
"""
import argparse
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

E2E_ADMIN = ("admin-e2e@rakurs.app", "admin-e2e-password")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8100)
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="rakurs-isolated-"))
    source = Path(__file__).resolve().parents[1] / "data" / "rakurs.db"
    src, dst = sqlite3.connect(source), sqlite3.connect(tmp / "copy.db")
    src.backup(dst)
    src.close()
    dst.close()
    os.environ.update({"DATABASE_URL": f"sqlite:///{(tmp / 'copy.db').as_posix()}", "SBERT_ENABLED": "false",
                       "ENVIRONMENT": "development", "PAYMENT_PROVIDER": "sandbox", "REGISTER_MAX_PER_WINDOW": "100000",
                       "ADMIN_EMAIL": E2E_ADMIN[0], "ADMIN_PASSWORD": E2E_ADMIN[1]})
    try:
        import uvicorn
        uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, log_level="warning")
    finally:
        from app.core.database import engine
        engine.dispose()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()

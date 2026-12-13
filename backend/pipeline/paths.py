"""Шляхи до даних пайплайну (спільні з конфігурацією застосунку)."""
from app.core.config import BACKEND_DIR, settings

DATA_DIR = BACKEND_DIR / "data"
RAW_DIR = DATA_DIR / "raw" / "ml-latest-small"
CACHE_DIR = DATA_DIR / "cache"
ARTIFACTS_DIR = settings.ARTIFACTS_DIR
MODEL_DIR = settings.SBERT_MODEL_DIR


def ensure_dirs() -> None:
    for d in (RAW_DIR, CACHE_DIR, ARTIFACTS_DIR):
        d.mkdir(parents=True, exist_ok=True)

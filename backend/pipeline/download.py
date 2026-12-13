"""Крок 0 пайплайну: завантаження відкритих даних і мовної моделі.

* MovieLens latest-small (GroupLens Research) — оцінки, теги, зв'язки з TMDB;
  якщо сервер GroupLens недоступний, використовується дзеркало на Hugging Face.
* Sentence-BERT paraphrase-multilingual-MiniLM-L12-v2 (~470 МБ) — необов'язково:
  без неї система працює з TF-IDF-класифікатором настрою та без семантичного пошуку.

    python -m pipeline.download            # дані + модель
    python -m pipeline.download --no-model # лише MovieLens
"""
from __future__ import annotations

import argparse
import io
import zipfile

import httpx

from pipeline.paths import MODEL_DIR, RAW_DIR, ensure_dirs

GROUPLENS_URL = "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip"
MIRROR_URL = "https://huggingface.co/datasets/johnidouglas/movie_lens_small_latest/resolve/main/{name}.csv"
FILES = ("movies", "ratings", "tags", "links")
SBERT_REPO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def download_movielens() -> None:
    if all((RAW_DIR / f"{f}.csv").exists() for f in FILES):
        print("MovieLens: вже завантажено")
        return
    try:
        r = httpx.get(GROUPLENS_URL, timeout=120, follow_redirects=True)
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            for f in FILES:
                (RAW_DIR / f"{f}.csv").write_bytes(z.read(f"ml-latest-small/{f}.csv"))
        print("MovieLens: завантажено з GroupLens")
    except Exception as exc:  # TLS/мережеві проблеми — пробуємо дзеркало
        print(f"GroupLens недоступний ({exc.__class__.__name__}), використовую дзеркало")
        for f in FILES:
            r = httpx.get(MIRROR_URL.format(name=f), timeout=120, follow_redirects=True)
            r.raise_for_status()
            (RAW_DIR / f"{f}.csv").write_bytes(r.content)
        print("MovieLens: завантажено з дзеркала Hugging Face")


def download_model() -> None:
    if (MODEL_DIR / "model.safetensors").exists():
        print("SBERT: вже завантажено")
        return
    from huggingface_hub import snapshot_download
    snapshot_download(SBERT_REPO, local_dir=str(MODEL_DIR),
                      allow_patterns=["*.json", "*.safetensors", "*.model", "1_Pooling/*"])
    print(f"SBERT: збережено в {MODEL_DIR}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-model", action="store_true", help="не завантажувати Sentence-BERT")
    args = parser.parse_args()
    ensure_dirs()
    download_movielens()
    if not args.no_model:
        download_model()


if __name__ == "__main__":
    main()

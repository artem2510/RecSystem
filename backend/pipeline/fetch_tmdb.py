"""Крок 1 пайплайну: збагачення каталогу MovieLens метаданими TMDB.

Для кожного фільму MovieLens, що має щонайменше ``MIN_RATINGS`` оцінок,
завантажується картка TMDB українською мовою (назва, опис, постер, жанри)
разом з англійськими перекладами, ключовими словами та творчою групою.
Англійський опис і ключові слова потрібні NLP-модулю емоційного аналізу.

Результати кешуються у ``data/cache/tmdb.jsonl`` — повторний запуск
докачує лише відсутні фільми.

Запуск:  python -m pipeline.fetch_tmdb
"""
from __future__ import annotations

import asyncio
import csv
import json
from collections import Counter

import httpx

from app.core.config import settings
from pipeline.paths import CACHE_DIR, RAW_DIR, ensure_dirs

MIN_RATINGS = 10
CONCURRENCY = 12
TMDB_URL = "https://api.themoviedb.org/3"


def _api_key() -> str:
    if not settings.TMDB_API_KEY:
        raise SystemExit("TMDB_API_KEY не задано (див. backend/.env.example)")
    return settings.TMDB_API_KEY


def select_movies() -> list[tuple[int, int]]:
    """Повертає пари (movielens_id, tmdb_id) для фільмів з достатньою кількістю оцінок."""
    counts: Counter[int] = Counter()
    with open(RAW_DIR / "ratings.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            counts[int(row["movieId"])] += 1

    pairs = []
    with open(RAW_DIR / "links.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ml_id = int(row["movieId"])
            if counts[ml_id] >= MIN_RATINGS and row["tmdbId"]:
                pairs.append((ml_id, int(row["tmdbId"])))
    return pairs


def _compact(ml_id: int, d: dict) -> dict:
    """Залишає лише потрібні поля, щоб кеш не роздувався."""
    translations = {t["iso_639_1"]: t["data"] for t in d.get("translations", {}).get("translations", [])}
    en = translations.get("en", {})
    crew = d.get("credits", {}).get("crew", [])
    return {
        "ml_id": ml_id,
        "tmdb_id": d["id"],
        "imdb_id": d.get("imdb_id"),
        "title": d.get("title"),
        "original_title": d.get("original_title"),
        "title_en": en.get("title") or d.get("original_title"),
        "overview": d.get("overview") or "",
        "overview_en": en.get("overview") or "",
        "tagline": d.get("tagline") or "",
        "tagline_en": en.get("tagline") or "",
        "release_date": d.get("release_date"),
        "runtime": d.get("runtime"),
        "genre_ids": [g["id"] for g in d.get("genres", [])],
        "keywords": [k["name"] for k in d.get("keywords", {}).get("keywords", [])],
        "poster_path": d.get("poster_path"),
        "backdrop_path": d.get("backdrop_path"),
        "vote_average": d.get("vote_average"),
        "vote_count": d.get("vote_count"),
        "popularity": d.get("popularity"),
        "original_language": d.get("original_language"),
        "directors": [c["name"] for c in crew if c.get("job") == "Director"],
        "cast": [c["name"] for c in d.get("credits", {}).get("cast", [])[:6]],
    }


async def _fetch_one(client: httpx.AsyncClient, sem: asyncio.Semaphore, key: str, ml_id: int, tmdb_id: int):
    params = {"api_key": key, "language": "uk-UA", "append_to_response": "keywords,translations,credits"}
    async with sem:
        for attempt in range(4):
            try:
                r = await client.get(f"{TMDB_URL}/movie/{tmdb_id}", params=params)
                if r.status_code == 429:
                    await asyncio.sleep(2 + attempt * 2)
                    continue
                if r.status_code == 404:
                    return None
                r.raise_for_status()
                return _compact(ml_id, r.json())
            except httpx.HTTPError:
                await asyncio.sleep(1 + attempt)
    return None


async def _fetch_genres(client: httpx.AsyncClient, key: str) -> None:
    out = {}
    for lang in ("uk", "en"):
        r = await client.get(f"{TMDB_URL}/genre/movie/list", params={"api_key": key, "language": lang})
        r.raise_for_status()
        for g in r.json()["genres"]:
            out.setdefault(g["id"], {})[lang] = g["name"]
    (CACHE_DIR / "tmdb_genres.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


async def main() -> None:
    ensure_dirs()
    key = _api_key()
    cache_file = CACHE_DIR / "tmdb.jsonl"
    done: set[int] = set()
    if cache_file.exists():
        for line in cache_file.read_text(encoding="utf-8").splitlines():
            done.add(json.loads(line)["ml_id"])

    todo = [(m, t) for m, t in select_movies() if m not in done]
    print(f"Потрібно завантажити: {len(todo)} (у кеші: {len(done)})")

    sem = asyncio.Semaphore(CONCURRENCY)
    async with httpx.AsyncClient(timeout=30) as client:
        await _fetch_genres(client, key)
        tasks = [_fetch_one(client, sem, key, m, t) for m, t in todo]
        with open(cache_file, "a", encoding="utf-8") as f:
            for i, coro in enumerate(asyncio.as_completed(tasks), 1):
                item = await coro
                if item:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
                if i % 200 == 0:
                    print(f"  {i}/{len(todo)}")
    print("Готово.")


if __name__ == "__main__":
    asyncio.run(main())

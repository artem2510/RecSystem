"""Крок 2 пайплайну: побудова каталогу та ознак фільмів.

Вихід (``data/artifacts``):
  * ``catalog.json``  — об'єднані метадані MovieLens + TMDB (для заповнення БД);
  * ``features.npz``  — матриці ознак:
      - ``sbert``      — семантичні ембединги описів (n × 384, L2-норм.);
      - ``lsa``        — TF-IDF + LSA ембединги (базлайн для порівняння);
      - ``emotions``   — підсумкові емоційні вектори e_i (n × 9);
      - ``emo_text`` / ``emo_prior`` — складові для абляційного аналізу;
      - ``coords``     — 2D-проекція простору фільмів (PCA) для «карти смаку».

Емоційний вектор фільму:
    s_ik  = cos(SBERT(опис_i), SBERT(прототип_k))
    z_ik  = (s_ik − mean_k) / std_k                    — стандартизація по емоції
    t_ik  = σ(τ · z_ik)                                — інтенсивність з тексту
    e_ik  = λ · t_ik + (1 − λ) · prior_k(жанри_i)      — злиття з жанровим пріором

Запуск:  python -m pipeline.build_features
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict

import numpy as np
from scipy.sparse.linalg import svds

from app.ml.emotions import EMOTIONS, genre_prior
from app.ml.sbert import SbertEncoder
from app.ml.text import TfidfVectorizer
from app.ml.user_model import pca
from pipeline.paths import ARTIFACTS_DIR, CACHE_DIR, MODEL_DIR, RAW_DIR, ensure_dirs

LAMBDA_TEXT = 0.6
TAU = 1.5
LSA_DIM = 128


def load_catalog() -> list[dict]:
    genres = json.loads((CACHE_DIR / "tmdb_genres.json").read_text(encoding="utf-8"))
    ml_titles = {}
    with open(RAW_DIR / "movies.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ml_titles[int(row["movieId"])] = row["title"]

    stats = defaultdict(list)
    with open(RAW_DIR / "ratings.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            stats[int(row["movieId"])].append(float(row["rating"]))

    items = []
    for line in (CACHE_DIR / "tmdb.jsonl").read_text(encoding="utf-8").splitlines():
        m = json.loads(line)
        if not m["overview_en"] and not m["overview"]:
            continue
        m["genres_en"] = [genres[str(g)]["en"] for g in m["genre_ids"] if str(g) in genres]
        m["ml_title"] = ml_titles.get(m["ml_id"])
        m["year"] = int(m["release_date"][:4]) if m.get("release_date") else None
        items.append(m)
    items.sort(key=lambda m: m["ml_id"])
    return items


def item_text(m: dict) -> str:
    parts = [m["title_en"] or "", m["tagline_en"], m["overview_en"] or m["overview"]]
    if m["keywords"]:
        parts.append("Keywords: " + ", ".join(m["keywords"][:20]) + ".")
    if m["genres_en"]:
        parts.append("Genres: " + ", ".join(m["genres_en"]) + ".")
    return " ".join(p for p in parts if p)


def lsa_embeddings(texts: list[str]) -> np.ndarray:
    X = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, max_features=30000).fit_transform(texts)
    U, S, _ = svds(X.astype(np.float64), k=LSA_DIM)
    Z = U * S
    return (Z / np.maximum(np.linalg.norm(Z, axis=1, keepdims=True), 1e-9)).astype(np.float32)


def emotion_vectors(sbert: np.ndarray, encoder: SbertEncoder, catalog: list[dict]):
    protos = encoder.encode([e.prototype for e in EMOTIONS])
    S = sbert @ protos.T
    Z = (S - S.mean(0)) / S.std(0)
    text = 1 / (1 + np.exp(-TAU * Z))
    prior = np.vstack([genre_prior(m["genre_ids"]) for m in catalog])
    return LAMBDA_TEXT * text + (1 - LAMBDA_TEXT) * prior, text, prior


def main() -> None:
    ensure_dirs()
    catalog = load_catalog()
    print(f"Каталог: {len(catalog)} фільмів")
    texts = [item_text(m) for m in catalog]

    encoder = SbertEncoder.load(MODEL_DIR)
    if encoder is None:
        raise SystemExit("Потрібна модель SBERT: python -m pipeline.download_data")
    print("SBERT-ембединги…")
    sbert = encoder.encode(texts)
    print("LSA-ембединги…")
    lsa = lsa_embeddings(texts)
    emotions, emo_text, emo_prior = emotion_vectors(sbert, encoder, catalog)
    coords, _, _ = pca(sbert.astype(np.float64), 2)
    coords = (coords - coords.mean(0)) / coords.std(0)

    np.savez_compressed(
        ARTIFACTS_DIR / "features.npz",
        movie_ids=np.array([m["ml_id"] for m in catalog]),
        sbert=sbert, lsa=lsa,
        emotions=emotions.astype(np.float32),
        emo_text=emo_text.astype(np.float32), emo_prior=emo_prior.astype(np.float32),
        coords=coords.astype(np.float32),
    )
    keep = ["ml_id", "tmdb_id", "imdb_id", "title", "original_title", "title_en", "ml_title", "overview",
            "overview_en", "tagline", "year", "release_date", "runtime", "genre_ids", "keywords", "poster_path",
            "backdrop_path", "vote_average", "vote_count", "popularity", "original_language", "directors", "cast"]
    (ARTIFACTS_DIR / "catalog.json").write_text(
        json.dumps([{k: m[k] for k in keep} for m in catalog], ensure_ascii=False), encoding="utf-8")
    (ARTIFACTS_DIR / "genres.json").write_text(
        (CACHE_DIR / "tmdb_genres.json").read_text(encoding="utf-8"), encoding="utf-8")
    print("Збережено артефакти у", ARTIFACTS_DIR)


if __name__ == "__main__":
    main()

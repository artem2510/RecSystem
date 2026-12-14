"""Крок 3 пайплайну: створення схеми БД і заповнення даними.

* жанри, фільми, емоційні теги та емоційні профілі фільмів — з артефактів;
* 610 користувачів спільноти MovieLens та їхні оцінки (колаборативний сигнал);
* демонстраційний акаунт з синтетичною історією взаємодій, щоб у захисті
  можна було одразу показати аналітику профілю.

Запуск:  python -m pipeline.seed_db [--reset]
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import func, insert, select, text

from app.core.database import Base, SessionLocal, engine
from app.core.migrate import upgrade_schema
from app.core.security import hash_password
from app.ml.emotions import EMOTIONS
from app.models import (EmotionTag, Genre, InteractionEvent, Movie, MovieEmotion, Rating, RecommendationLog,
                        User, UserPreference, WatchlistItem, movie_genre)
from pipeline.paths import ARTIFACTS_DIR, RAW_DIR

DEMO_EMAIL = "demo@rakurs.app"
DEMO_PASSWORD = "kino-vechir-2026"


def seed_catalog(db) -> list[dict]:
    genres = json.loads((ARTIFACTS_DIR / "genres.json").read_text(encoding="utf-8"))
    db.execute(insert(Genre), [{"id": int(k), "name": v["uk"].capitalize(), "name_en": v["en"]}
                               for k, v in genres.items()])
    catalog = json.loads((ARTIFACTS_DIR / "catalog.json").read_text(encoding="utf-8"))
    db.execute(insert(Movie), [{
        "id": m["ml_id"], "tmdb_id": m["tmdb_id"], "imdb_id": m["imdb_id"],
        "title": m["title"] or m["title_en"], "original_title": m["original_title"], "title_en": m["title_en"],
        "overview": m["overview"] or None, "overview_en": m["overview_en"] or None,
        "tagline": m["tagline"] or None, "release_year": m["year"], "runtime": m["runtime"],
        "original_language": m["original_language"], "poster_path": m["poster_path"],
        "backdrop_path": m["backdrop_path"], "directors": m["directors"], "cast": m["cast"],
        "keywords": m["keywords"][:25],
    } for m in catalog])
    db.execute(insert(movie_genre), [{"movie_id": m["ml_id"], "genre_id": g}
                                     for m in catalog for g in m["genre_ids"] if str(g) in genres])

    db.execute(insert(EmotionTag), [{"id": i + 1, "code": e.code, "name": e.name, "color": e.color}
                                    for i, e in enumerate(EMOTIONS)])
    f = np.load(ARTIFACTS_DIR / "features.npz")
    rows = []
    for mid, vec in zip(f["movie_ids"], f["emotions"]):
        rows.extend({"movie_id": int(mid), "tag_id": k + 1, "strength_score": round(float(v), 4)}
                    for k, v in enumerate(vec))
    db.execute(insert(MovieEmotion), rows)
    return catalog


def seed_community(db, movie_ids: set[int]) -> None:
    with open(RAW_DIR / "ratings.csv", encoding="utf-8") as f:
        data = [r for r in csv.DictReader(f) if int(r["movieId"]) in movie_ids]
    users = sorted({int(r["userId"]) for r in data})
    # id користувачів спільноти = userId MovieLens (1..610); власні акаунти починаються з 1000
    db.execute(insert(User), [{"id": u, "display_name": f"MovieLens #{u}", "is_community": True,
                               "onboarding_completed": True, "created_at": datetime(2018, 9, 1)} for u in users])
    db.execute(insert(Rating), [{"user_id": int(r["userId"]), "movie_id": int(r["movieId"]),
                                 "rating_value": float(r["rating"]),
                                 "created_at": datetime.fromtimestamp(int(r["timestamp"]))} for r in data])
    print(f"  спільнота: {len(users)} користувачів, {len(data)} оцінок")


def seed_demo(db, catalog: list[dict]) -> None:
    """Демо-профіль «шанувальник фантастики та комедій, уникає жахів».

    Оцінки синтезуються правилом над жанрами з шумом, події — з типовим
    добовим ритмом (вечори буднів — «розслабитися», вихідні — пригоди).
    """
    rng = random.Random(2026)
    now = datetime.now().replace(second=0, microsecond=0)
    demo = User(id=1000, email=DEMO_EMAIL, display_name="Демо-користувач",
                password_hash=hash_password(DEMO_PASSWORD), onboarding_completed=True,
                created_at=now - timedelta(days=62))
    db.add(demo)
    db.flush()
    for gid in (878, 12, 35):
        db.add(UserPreference(user_id=demo.id, genre_id=gid, weight=1.0))

    counts = dict(db.execute(select(Rating.movie_id, func.count()).group_by(Rating.movie_id)).all())
    popular = sorted(catalog, key=lambda m: -counts.get(m["ml_id"], 0))[:260]
    pool = rng.sample(popular, 42)

    def rule(m):
        g = set(m["genre_ids"])
        x = 3.0 + 1.1 * bool(g & {878, 12, 16}) + 0.6 * (35 in g) - 1.6 * (27 in g) - 0.5 * (10749 in g)
        x += 0.25 * ((m["vote_average"] or 6.5) - 6.5) + rng.gauss(0, 0.45)
        return float(min(5.0, max(1.0, round(x * 2) / 2)))

    t = now - timedelta(days=60)
    for m in pool:
        t += timedelta(hours=rng.randint(10, 40))
        db.add(Rating(user_id=demo.id, movie_id=m["ml_id"], rating_value=rule(m), created_at=t))
        db.add(InteractionEvent(user_id=demo.id, movie_id=m["ml_id"], event_type="view",
                                value=rng.randint(20, 180), created_at=t - timedelta(minutes=3)))

    rest = [m for m in popular if m not in pool]
    for m in rng.sample(rest, 6):
        db.add(WatchlistItem(user_id=demo.id, movie_id=m["ml_id"], created_at=now - timedelta(days=rng.randint(1, 30))))

    plan = [("relax", (0, 1, 2, 3), (19, 23)), ("uplifting", (0, 1, 2, 3, 4), (18, 22)),
            ("escape", (5, 6), (14, 22)), ("thrill", (4, 5), (21, 24)), ("think", (6,), (11, 16))]
    for day in range(58, 0, -1):
        date = now - timedelta(days=day)
        for ctx, weekdays, (h0, h1) in plan:
            if date.weekday() in weekdays and rng.random() < 0.45:
                ts = date.replace(hour=rng.randrange(h0, h1), minute=rng.randrange(60))
                shown = rng.sample(rest, 18)
                log = RecommendationLog(user_id=demo.id, context=ctx, weights={},
                                        items=[{"movie_id": m["ml_id"], "rank": r + 1} for r, m in enumerate(shown)],
                                        latency_ms=rng.uniform(25, 90), created_at=ts)
                db.add(log)
                db.flush()
                db.add(InteractionEvent(user_id=demo.id, event_type="context_select", context=ctx, created_at=ts))
                for m in rng.sample(shown, rng.randint(0, 3)):
                    db.add(InteractionEvent(user_id=demo.id, movie_id=m["ml_id"], event_type="rec_click",
                                            context=ctx, recommendation_id=log.id,
                                            created_at=ts + timedelta(minutes=rng.randint(1, 15))))
    print(f"  демо-акаунт: {DEMO_EMAIL} / {DEMO_PASSWORD}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="видалити й створити схему заново")
    args = parser.parse_args()
    if args.reset:
        Base.metadata.drop_all(engine)
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    upgrade_schema()
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Movie)):
            print("БД уже заповнена (використайте --reset для повного перестворення)")
            return
        print("Заповнення БД…")
        catalog = seed_catalog(db)
        seed_community(db, {m["ml_id"] for m in catalog})
        seed_demo(db, catalog)
        if engine.dialect.name == "postgresql":  # id задано явно, тому лічильник треба зрушити
            db.execute(text("""SELECT setval(pg_get_serial_sequence('"user"', 'id'), (SELECT max(id) FROM "user"))"""))
        db.commit()
    print("Готово.")


if __name__ == "__main__":
    main()

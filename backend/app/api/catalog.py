"""Каталог фільмів, таксономія жанрів/емоцій/контекстів, семантичний пошук."""
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import optional_user, to_plain
from app.core.database import get_db
from app.ml.emotions import CONTEXTS, EMOTION_INDEX, EMOTIONS
from app.models import ROLE_ADMIN, HiddenMovie, Movie, Rating, User, WatchlistItem
from app.services.engine import engine
from app.services.signals import load_signals
from app.services.watch import DEFAULT_REGION, watch_providers

router = APIRouter(tags=["Каталог"])


@router.get("/taxonomy")
def taxonomy():
    s = engine.state
    return {"emotions": [{"code": e.code, "name": e.name, "color": e.color} for e in EMOTIONS],
            "contexts": [{"code": c.code, "name": c.name, "description": c.description,
                          "target": c.target} for c in CONTEXTS],
            "genres": [{"id": g, "name": s.genre_names[g], "count": int(s.GM[:, j].sum())}
                       for j, g in enumerate(s.genre_ids)]}


SORTS = {"popular", "rating", "newest", "oldest", "title"}


@router.get("/movies")
def list_movies(q: str | None = None, genre: int | None = None, emotion: str | None = None,
                year_from: int | None = None, year_to: int | None = None,
                sort: str = "popular", page: int = Query(1, ge=1), size: int = Query(24, ge=1, le=100)):
    """Фільтрація в пам'яті рушія; запит ``q`` поєднує збіг за назвою
    із семантичним пошуком SBERT за змістом опису."""
    s = engine.state
    rows = np.flatnonzero(s.published).tolist()
    if genre:
        rows = [i for i in rows if genre in s.meta[i]["genre_ids"]]
    if year_from:
        rows = [i for i in rows if (s.meta[i]["year"] or 0) >= year_from]
    if year_to:
        rows = [i for i in rows if (s.meta[i]["year"] or 9999) <= year_to]
    if emotion:
        k = EMOTION_INDEX.get(emotion)
        if k is not None:
            rows = [i for i in rows if s.emotions[i, k] >= 0.6]
    semantic = False
    if q and q.strip():
        ql = q.strip().lower()
        allowed = set(rows)
        hits = [i for i in rows if ql in s.meta[i]["search"]]
        hits.sort(key=lambda i: -s.count[i])
        hit_set = set(hits)
        sem = [s.row_of[m] for m, _ in engine.semantic_search(q, k=60)]
        sem = [i for i in sem if i in allowed and i not in hit_set]
        semantic = bool(sem)
        rows = hits + sem
    else:
        key = {"popular": lambda i: -s.count[i], "rating": lambda i: -s.quality[i],
               "newest": lambda i: -(s.meta[i]["year"] or 0), "oldest": lambda i: s.meta[i]["year"] or 9999,
               "title": lambda i: s.meta[i]["title"].lower()}.get(sort if sort in SORTS else "popular")
        rows.sort(key=key)
    page_rows = rows[(page - 1) * size: page * size]
    return {"total": len(rows), "page": page, "size": size, "semantic": semantic,
            "items": [engine.card(i) for i in page_rows]}


@router.get("/movies/{movie_id}")
def movie_detail(movie_id: int, db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    m = _published_movie(db, movie_id, user)
    sig = load_signals(db, user.id) if user else None
    state = None
    if user:
        state = {
            "rating": db.scalar(select(Rating.rating_value)
                                .where(Rating.user_id == user.id, Rating.movie_id == movie_id)),
            "watchlist": db.get(WatchlistItem, (user.id, movie_id)) is not None,
            "hidden": db.get(HiddenMovie, (user.id, movie_id)) is not None,
        }
    return to_plain({**engine.card(engine.state.row_of[movie_id]),
                     "overview": m.overview or m.overview_en, "tagline": m.tagline,
                     "backdrop_path": m.backdrop_path, "directors": m.directors, "cast": m.cast,
                     "imdb_id": m.imdb_id, "user_state": state, **engine.movie_insight(movie_id, sig)})


def _published_movie(db: Session, movie_id: int, user: User | None) -> Movie:
    m = db.get(Movie, movie_id)
    if not m or movie_id not in engine.state.row_of or not (m.is_published or (user and user.role == ROLE_ADMIN)):
        raise HTTPException(404, "Фільм не знайдено")
    return m


@router.get("/movies/{movie_id}/watch")
def where_to_watch(movie_id: int, region: str = Query(DEFAULT_REGION, pattern="^[A-Za-z]{2}$"),
                   db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    """FR-22: легальні сервіси, де фільм доступний у країні ``region`` (ISO 3166-1, дані JustWatch через TMDB)."""
    return watch_providers.for_movie(_published_movie(db, movie_id, user).tmdb_id, region)


@router.get("/movies/{movie_id}/similar")
def similar(movie_id: int, k: int = Query(12, ge=1, le=40)):
    if movie_id not in engine.state.row_of:
        raise HTTPException(404, "Фільм не знайдено")
    return to_plain(engine.similar(movie_id, k))

"""Взаємодії користувача: оцінки (FR-03), вподобання (FR-02), список, приховані (FR-07), події."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.database import get_db
from app.models import (Genre, HiddenMovie, InteractionEvent, Movie, Rating, User, UserPreference,
                        WatchlistItem)
from app.services.engine import engine

router = APIRouter(tags=["Взаємодії"])


def _movie_or_404(db: Session, movie_id: int) -> Movie:
    m = db.get(Movie, movie_id)
    if not m:
        raise HTTPException(404, "Фільм не знайдено")
    return m


def _cards(movie_ids: list[int]) -> list[dict]:
    s = engine.state
    return [engine.card(s.row_of[m]) for m in movie_ids if m in s.row_of]


# ---------------------------------------------------------------- ratings

class RatingIn(BaseModel):
    movie_id: int
    rating_value: float = Field(ge=0.5, le=5.0, multiple_of=0.5)


def _save_rating(db: Session, user_id: int, body: RatingIn) -> int:
    """Оцінка та подія журналу зберігаються однією транзакцією."""
    r = db.scalar(select(Rating).where(Rating.user_id == user_id, Rating.movie_id == body.movie_id))
    if r is None:
        r = Rating(user_id=user_id, movie_id=body.movie_id)
        db.add(r)
    r.rating_value = body.rating_value
    db.add(InteractionEvent(user_id=user_id, movie_id=body.movie_id, event_type="rate", value=body.rating_value))
    db.commit()
    return r.id


@router.post("/ratings")
def rate(body: RatingIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _movie_or_404(db, body.movie_id)
    try:
        rating_id = _save_rating(db, user.id, body)
    except IntegrityError:  # паралельний запит щойно створив цю саму оцінку — оновлюємо її
        db.rollback()
        rating_id = _save_rating(db, user.id, body)
    engine.on_rating_changed(db, body.movie_id)
    return {"status": "success", "rating_id": rating_id}


@router.delete("/ratings/{movie_id}")
def unrate(movie_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(Rating).where(Rating.user_id == user.id, Rating.movie_id == movie_id))
    db.commit()
    engine.on_rating_changed(db, movie_id)
    return {"status": "success"}


@router.get("/me/ratings")
def my_ratings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Rating.movie_id, Rating.rating_value, Rating.created_at)
                      .where(Rating.user_id == user.id).order_by(Rating.created_at.desc())).all()
    s = engine.state
    return [{**engine.card(s.row_of[m]), "my_rating": v, "rated_at": t.isoformat()}
            for m, v, t in rows if m in s.row_of]


# ---------------------------------------------------------------- preferences / onboarding

class PreferencesIn(BaseModel):
    genre_ids: list[int] = Field(max_length=19)


@router.get("/me/preferences")
def get_preferences(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"genre_ids": list(db.scalars(select(UserPreference.genre_id).where(UserPreference.user_id == user.id)))}


@router.put("/me/preferences")
def set_preferences(body: PreferencesIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    valid = set(db.scalars(select(Genre.id)))
    db.execute(delete(UserPreference).where(UserPreference.user_id == user.id))
    for gid in dict.fromkeys(body.genre_ids):
        if gid in valid:
            db.add(UserPreference(user_id=user.id, genre_id=gid, weight=1.0))
    db.commit()
    return {"status": "success"}


@router.post("/me/onboarding/complete")
def complete_onboarding(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.onboarding_completed = True
    db.add(user)
    db.commit()
    return {"status": "success"}


@router.get("/onboarding/movies")
def onboarding_movies():
    """Кандидати для первинного оцінювання, обрані методом активного навчання."""
    return engine.onboarding_candidates()


# ---------------------------------------------------------------- watchlist / hidden

def _toggle(model, add: bool, user: User, movie_id: int, db: Session, event: str):
    _movie_or_404(db, movie_id)
    if add:
        db.merge(model(user_id=user.id, movie_id=movie_id))
        db.add(InteractionEvent(user_id=user.id, movie_id=movie_id, event_type=event))
    else:
        db.execute(delete(model).where(model.user_id == user.id, model.movie_id == movie_id))
    db.commit()
    return {"status": "success"}


@router.put("/me/watchlist/{movie_id}")
def add_watchlist(movie_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _toggle(WatchlistItem, True, user, movie_id, db, "watchlist_add")


@router.delete("/me/watchlist/{movie_id}")
def remove_watchlist(movie_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _toggle(WatchlistItem, False, user, movie_id, db, "watchlist_remove")


@router.get("/me/watchlist")
def get_watchlist(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _cards(list(db.scalars(select(WatchlistItem.movie_id).where(WatchlistItem.user_id == user.id)
                                  .order_by(WatchlistItem.created_at.desc()))))


@router.put("/me/hidden/{movie_id}")
def hide(movie_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _toggle(HiddenMovie, True, user, movie_id, db, "hide")


@router.delete("/me/hidden/{movie_id}")
def unhide(movie_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _toggle(HiddenMovie, False, user, movie_id, db, "unhide")


@router.get("/me/hidden")
def get_hidden(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _cards(list(db.scalars(select(HiddenMovie.movie_id).where(HiddenMovie.user_id == user.id))))


# ---------------------------------------------------------------- implicit feedback

class EventIn(BaseModel):
    event_type: Literal["view", "rec_click", "explanation_open", "search", "similar_click", "watch_click"]
    movie_id: int | None = None
    value: float | None = Field(None, ge=0, le=36000)
    context: str | None = Field(None, max_length=32)
    recommendation_id: int | None = None


@router.post("/events", status_code=202)
def log_event(body: EventIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.movie_id is not None and not db.get(Movie, body.movie_id):
        raise HTTPException(404, "Фільм не знайдено")
    db.add(InteractionEvent(user_id=user.id, **body.model_dump()))
    db.commit()
    return {"status": "accepted"}

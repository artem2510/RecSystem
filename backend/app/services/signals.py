"""Збирання сигналів користувача з БД для рушія рекомендацій."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import HiddenMovie, InteractionEvent, Rating, UserPreference, WatchlistItem, utcnow
from app.services.state import UserSignals

DWELL_WINDOW_DAYS = 90


def load_signals(db: Session, user_id: int) -> UserSignals:
    ratings = db.execute(select(Rating.movie_id, Rating.rating_value).where(Rating.user_id == user_id)).all()
    prefs = db.execute(select(UserPreference.genre_id, UserPreference.weight)
                       .where(UserPreference.user_id == user_id)).all()
    hidden = db.scalars(select(HiddenMovie.movie_id).where(HiddenMovie.user_id == user_id)).all()
    watch = db.scalars(select(WatchlistItem.movie_id).where(WatchlistItem.user_id == user_id)).all()
    dwell: dict[int, float] = defaultdict(float)
    since = utcnow() - timedelta(days=DWELL_WINDOW_DAYS)
    for mid, val in db.execute(select(InteractionEvent.movie_id, InteractionEvent.value).where(
            InteractionEvent.user_id == user_id, InteractionEvent.event_type == "view",
            InteractionEvent.movie_id.is_not(None), InteractionEvent.created_at >= since)):
        dwell[mid] += val or 0.0
    return UserSignals(
        user_id=user_id,
        rated_ids=[r[0] for r in ratings], ratings=[r[1] for r in ratings],
        explicit_genres={g: w for g, w in prefs},
        hidden_ids=set(hidden), watchlist_ids=set(watch), dwell=dict(dwell),
    )

"""ORM-модель бази даних (3НФ).

Сутності: USER, MOVIE, GENRE, MOVIE_GENRE, USER_PREFERENCE, RATING,
EMOTION_TAG, MOVIE_EMOTION, HIDDEN_MOVIE, WATCHLIST, INTERACTION_EVENT,
RECOMMENDATION_LOG, SUBSCRIPTION, PAYMENT, ADMIN_ACTION.

Зміни схеми оформлюються міграціями Alembic (backend/migrations).
"""
from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Index,
                        Integer, String, Table, Text, UniqueConstraint, true)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


ROLE_USER, ROLE_ADMIN = "user", "admin"

movie_genre = Table(
    "movie_genre", Base.metadata,
    Column("movie_id", ForeignKey("movie.id", ondelete="CASCADE"), primary_key=True),
    Column("genre_id", ForeignKey("genre.id", ondelete="CASCADE"), primary_key=True),
)


class User(Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    display_name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Користувачі спільноти MovieLens — джерело колаборативного сигналу, без входу в систему
    is_community: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    role: Mapped[str] = mapped_column(String(16), default=ROLE_USER, server_default=ROLE_USER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # «Код смаку»: користувач сам створює його, щоб друзі могли підбирати фільми разом із ним
    taste_code: Mapped[str | None] = mapped_column(String(16), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Genre(Base):
    __tablename__ = "genre"
    id: Mapped[int] = mapped_column(primary_key=True)  # ідентифікатор жанру TMDB
    name: Mapped[str] = mapped_column(String(60))
    name_en: Mapped[str] = mapped_column(String(60))


class Movie(Base):
    __tablename__ = "movie"
    id: Mapped[int] = mapped_column(primary_key=True)  # movieId MovieLens
    tmdb_id: Mapped[int] = mapped_column(Integer, unique=True)
    imdb_id: Mapped[str | None] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(300), index=True)
    original_title: Mapped[str | None] = mapped_column(String(300))
    title_en: Mapped[str | None] = mapped_column(String(300))
    overview: Mapped[str | None] = mapped_column(Text)
    overview_en: Mapped[str | None] = mapped_column(Text)
    tagline: Mapped[str | None] = mapped_column(String(500))
    release_year: Mapped[int | None] = mapped_column(Integer, index=True)
    runtime: Mapped[int | None] = mapped_column(Integer)
    original_language: Mapped[str | None] = mapped_column(String(8))
    poster_path: Mapped[str | None] = mapped_column(String(120))
    backdrop_path: Mapped[str | None] = mapped_column(String(120))
    directors: Mapped[list] = mapped_column(JSON, default=list)
    cast: Mapped[list] = mapped_column(JSON, default=list)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    # Модерація каталогу: зняті з публікації фільми не показуються й не рекомендуються
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    genres: Mapped[list[Genre]] = relationship(secondary=movie_genre, lazy="selectin")


class EmotionTag(Base):
    __tablename__ = "emotion_tag"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    color: Mapped[str] = mapped_column(String(9))


class MovieEmotion(Base):
    __tablename__ = "movie_emotion"
    movie_id: Mapped[int] = mapped_column(ForeignKey("movie.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("emotion_tag.id", ondelete="CASCADE"), primary_key=True)
    strength_score: Mapped[float] = mapped_column(Float)


class UserPreference(Base):
    __tablename__ = "user_preference"
    __table_args__ = (UniqueConstraint("user_id", "genre_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    genre_id: Mapped[int] = mapped_column(ForeignKey("genre.id", ondelete="CASCADE"))
    weight: Mapped[float] = mapped_column(Float, default=1.0)


class Rating(Base):
    __tablename__ = "rating"
    __table_args__ = (
        UniqueConstraint("user_id", "movie_id"),
        CheckConstraint("rating_value >= 0.5 AND rating_value <= 5.0"),
        Index("ix_rating_movie", "movie_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movie.id", ondelete="CASCADE"))
    rating_value: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class HiddenMovie(Base):
    """FR-07: фільми, які користувач приховав з рекомендацій."""
    __tablename__ = "hidden_movie"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movie.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WatchlistItem(Base):
    __tablename__ = "watchlist"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movie.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class InteractionEvent(Base):
    """Неявний зворотний зв'язок: перегляди карток, час перегляду, кліки, пояснення."""
    __tablename__ = "interaction_event"
    __table_args__ = (Index("ix_event_user_time", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    movie_id: Mapped[int | None] = mapped_column(ForeignKey("movie.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(32))
    value: Mapped[float | None] = mapped_column(Float)
    context: Mapped[str | None] = mapped_column(String(32))
    recommendation_id: Mapped[int | None] = mapped_column(ForeignKey("recommendation_log.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RecommendationLog(Base):
    """Журнал видачі: ваги, компоненти та позиції — основа онлайн-метрик (CTR, конверсія в оцінку)."""
    __tablename__ = "recommendation_log"
    __table_args__ = (Index("ix_reclog_user_time", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    context: Mapped[str | None] = mapped_column(String(32))
    query_text: Mapped[str | None] = mapped_column(String(300))
    weights: Mapped[dict] = mapped_column(JSON)
    items: Mapped[list] = mapped_column(JSON)
    latency_ms: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Subscription(Base):
    """Поточна підписка користувача; історія — у PAYMENT."""
    __tablename__ = "subscription"
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)
    plan_code: Mapped[str] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    current_period_end: Mapped[datetime] = mapped_column(DateTime, index=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True)


class Payment(Base):
    """Платіж: створюється в стані pending, завершується підписаним сповіщенням провайдера."""
    __tablename__ = "payment"
    __table_args__ = (CheckConstraint("amount > 0"), CheckConstraint("status IN ('pending', 'paid', 'failed')"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # UUID, він же номер замовлення у провайдера
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    plan_code: Mapped[str] = mapped_column(String(32))
    amount: Mapped[int] = mapped_column(Integer)  # у копійках
    currency: Mapped[str] = mapped_column(String(3), default="UAH")
    provider: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)


class AdminAction(Base):
    """Журнал дій адміністраторів."""
    __tablename__ = "admin_action"
    id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(48))
    target: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

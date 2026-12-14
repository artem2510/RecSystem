"""Панель адміністратора (FR-11, FR-18…FR-20): огляд, користувачі, модерація каталогу, перенавчання, журнал дій.

Доступ лише для ролі ``admin`` — залежність ``require_admin`` діє на весь маршрутизатор.
"""
from datetime import timedelta
from typing import Literal

import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.database import get_db
from app.models import (ROLE_ADMIN, AdminAction, InteractionEvent, Movie, Rating, RecommendationLog, Subscription, User,
                        utcnow)
from app.services.billing import revenue_metrics
from app.services.engine import engine

router = APIRouter(prefix="/admin", tags=["Адміністрування"], dependencies=[Depends(require_admin)])


def audit(db: Session, admin: User, action: str, target: str | None = None, **details) -> None:
    """Додає запис до журналу; зберігається разом зі зміною в одній транзакції."""
    db.add(AdminAction(admin_id=admin.id, action=action, target=target, details=details))


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    now = utcnow()
    people = select(func.count()).select_from(User).where(User.is_community.is_(False))
    active = select(func.count(func.distinct(InteractionEvent.user_id)))
    latency = np.array(db.scalars(select(RecommendationLog.latency_ms)
                                  .where(RecommendationLog.created_at >= now - timedelta(days=7))).all() or [0.0])
    s = engine.state
    return {
        "users": {"total": db.scalar(people), "blocked": db.scalar(people.where(User.is_active.is_(False))),
                  "new_7d": db.scalar(people.where(User.created_at >= now - timedelta(days=7))),
                  "active_7d": db.scalar(active.where(InteractionEvent.created_at >= now - timedelta(days=7)))},
        "catalog": {"total": len(s.movie_ids), "unpublished": int((~s.published).sum())},
        "revenue": revenue_metrics(db),
        "model": {"trained_at": s.trained_at.isoformat(), "train_seconds": round(s.train_seconds, 2),
                  "ratings": s.n_ratings, "sbert": engine.encoder is not None},
        "watch_clicks_30d": db.scalar(select(func.count()).select_from(InteractionEvent).where(
            InteractionEvent.event_type == "watch_click", InteractionEvent.created_at >= now - timedelta(days=30))),
        "group_sessions_30d": db.scalar(select(func.count()).select_from(InteractionEvent).where(
            InteractionEvent.event_type == "group_session", InteractionEvent.created_at >= now - timedelta(days=30))),
        "latency_7d": {"p50": round(float(np.percentile(latency, 50)), 1),
                       "p95": round(float(np.percentile(latency, 95)), 1)},
    }


# ---------------------------------------------------------------- користувачі

class UserPatch(BaseModel):
    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None


@router.get("/users")
def users(q: str = "", page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    where = [User.is_community.is_(False)]
    if q.strip():
        where.append(or_(User.email.icontains(q.strip(), autoescape=True),
                         User.display_name.icontains(q.strip(), autoescape=True)))
    n_ratings = select(func.count()).where(Rating.user_id == User.id).correlate(User).scalar_subquery()
    rows = db.execute(select(User, n_ratings, Subscription.current_period_end)
                      .outerjoin(Subscription, Subscription.user_id == User.id).where(*where)
                      .order_by(User.created_at.desc(), User.id.desc()).offset((page - 1) * size).limit(size)).all()
    now = utcnow()
    return {"total": db.scalar(select(func.count()).select_from(User).where(*where)), "page": page, "size": size,
            "items": [{"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role,
                       "is_active": u.is_active, "created_at": u.created_at.isoformat(), "ratings": n,
                       "premium": bool(end and end > now)} for u, n, end in rows]}


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserPatch, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None or target.is_community:
        raise HTTPException(404, "Користувача не знайдено")
    if target.id == admin.id:
        raise HTTPException(409, "Не можна змінити роль або заблокувати самого себе")
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(target, field, value)
    audit(db, admin, "user.update", f"user:{user_id}", **changes)
    db.commit()
    return {"id": target.id, "role": target.role, "is_active": target.is_active}


# ---------------------------------------------------------------- каталог

class MoviePatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    overview: str | None = Field(None, max_length=5000)
    is_published: bool | None = None


@router.get("/movies")
def movies(q: str = "", only_unpublished: bool = False, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
           db: Session = Depends(get_db)):
    where = []
    if q.strip():
        where.append(or_(Movie.title.icontains(q.strip(), autoescape=True),
                         Movie.title_en.icontains(q.strip(), autoescape=True)))
    if only_unpublished:
        where.append(Movie.is_published.is_(False))
    rows = db.scalars(select(Movie).where(*where).order_by(Movie.title).offset((page - 1) * size).limit(size)).all()
    return {"total": db.scalar(select(func.count()).select_from(Movie).where(*where)), "page": page, "size": size,
            "items": [{"id": m.id, "title": m.title, "title_en": m.title_en, "year": m.release_year,
                       "overview": m.overview, "is_published": m.is_published, "poster_path": m.poster_path}
                      for m in rows]}


@router.patch("/movies/{movie_id}")
def update_movie(movie_id: int, body: MoviePatch, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(404, "Фільм не знайдено")
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(movie, field, value)
    audit(db, admin, "movie.update", f"movie:{movie_id}", **changes)
    db.commit()
    engine.sync_movie(movie_id, movie.title, movie.is_published)
    return {"id": movie.id, "title": movie.title, "is_published": movie.is_published}


# ---------------------------------------------------------------- модель і журнал

@router.post("/model/retrain", status_code=202)
def retrain(tasks: BackgroundTasks, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    audit(db, admin, "model.retrain")
    db.commit()
    tasks.add_task(engine.retrain)
    return {"status": "accepted"}


@router.get("/audit")
def audit_log(limit: int = Query(30, ge=1, le=200), db: Session = Depends(get_db)):
    rows = db.execute(select(AdminAction, User.display_name).outerjoin(User, User.id == AdminAction.admin_id)
                      .order_by(AdminAction.id.desc()).limit(limit)).all()
    return [{"id": a.id, "admin": name, "action": a.action, "target": a.target, "details": a.details,
             "created_at": a.created_at.isoformat()} for a, name in rows]


def ensure_admin(db: Session, email: str, password_hash: str) -> User:
    """Створює адміністратора або надає роль наявному користувачеві (пароль при цьому не змінюється)."""
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        user = User(email=email.lower(), display_name="Адміністратор", password_hash=password_hash,
                    onboarding_completed=True)
        db.add(user)
    user.role, user.is_active = ROLE_ADMIN, True
    db.commit()
    return user

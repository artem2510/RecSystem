"""Аналітика користувача та дослідницька «лабораторія»."""
import json
from collections import Counter

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, to_plain
from app.core.config import settings
from app.core.database import get_db
from app.models import InteractionEvent, Rating, RecommendationLog, User
from app.services.analytics import taste_map, user_analytics
from app.services.engine import engine
from app.services.signals import load_signals

router = APIRouter(tags=["Аналітика"])


@router.get("/me/analytics")
def analytics(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return to_plain(user_analytics(db, engine, user, load_signals(db, user.id)))


@router.get("/me/taste-map")
def my_taste_map(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return to_plain(taste_map(engine, load_signals(db, user.id)))


def _artifact(name: str, command: str) -> dict:
    path = settings.ARTIFACTS_DIR / name
    if not path.exists():
        raise HTTPException(404, f"Результати відсутні: запустіть {command}")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/lab/evaluation")
def evaluation():
    """Результати офлайн-експериментів E1–E10."""
    return _artifact("evaluation.json", "python -m pipeline.evaluate")


@router.get("/lab/load-test")
def load_test():
    """Результати навантажувального тестування (Load, Stress, Spike)."""
    return _artifact("load_test.json", "python -m tests.load.run")


@router.get("/lab/model")
def model_info():
    s = engine.state
    return to_plain({
        "items": len(s.movie_ids), "users": s.n_users, "ratings": s.n_ratings,
        "density": s.n_ratings / (s.n_users * len(s.movie_ids)), "trained_at": s.trained_at.isoformat(),
        "train_seconds": round(s.train_seconds, 2),
        "mf_factors": s.mf.cfg.factors, "ials_factors": s.ials.cfg.factors,
        "sbert_loaded": engine.encoder is not None, "embedding_dim": int(s.X.shape[1]),
        "weights": dict(engine.cfg.__dict__)})


@router.get("/lab/online")
def online_metrics(db: Session = Depends(get_db)):
    """Онлайн-метрики з журналів: CTR, конверсія в оцінку, затримка, розподіл контекстів."""
    logs = db.execute(select(RecommendationLog.user_id, RecommendationLog.items, RecommendationLog.latency_ms,
                             RecommendationLog.context, RecommendationLog.created_at)).all()
    impressions = sum(len(log.items) for log in logs)
    clicks = db.scalar(select(func.count()).select_from(InteractionEvent)
                       .where(InteractionEvent.event_type == "rec_click")) or 0
    # конверсія: рекомендований фільм пізніше оцінено тим самим користувачем
    recommended: dict[tuple[int, int], object] = {}
    for log in logs:
        for it in log.items:
            recommended.setdefault((log.user_id, it["movie_id"]), log.created_at)
    app_users = select(User.id).where(User.is_community.is_(False))
    rated = db.execute(select(Rating.user_id, Rating.movie_id, Rating.rating_value, Rating.created_at)
                       .where(Rating.user_id.in_(app_users))).all()
    conv = [v for u, m, v, t in rated if (u, m) in recommended and t >= recommended[(u, m)]]
    lat = np.array([log.latency_ms for log in logs]) if logs else np.array([0.0])
    ctx = Counter(log.context for log in logs if log.context)
    return to_plain({
        "sessions": len(logs), "impressions": impressions, "clicks": clicks,
        "ctr": clicks / impressions if impressions else 0.0,
        "rated_after_recommendation": len(conv),
        "mean_rating_of_recommended": float(np.mean(conv)) if conv else None,
        "latency_ms": {"mean": float(lat.mean()), "p50": float(np.percentile(lat, 50)),
                       "p95": float(np.percentile(lat, 95))},
        "contexts": dict(ctx),
        "app_users": db.scalar(select(func.count()).select_from(User).where(User.is_community.is_(False))),
    })

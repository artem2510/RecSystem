"""FR-04, FR-05, FR-06: персональні рекомендації з урахуванням емоційного контексту."""
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user, to_plain
from app.core.database import get_db
from app.ml.emotions import CONTEXT_BY_CODE
from app.models import InteractionEvent, RecommendationLog, User
from app.services.billing import entitlements, mood_queries_today
from app.services.engine import engine
from app.services.signals import load_signals

router = APIRouter(tags=["Рекомендації"])


def _check_plan(db: Session, user: User, *, limit: int, query: str | None, diversity: float | None,
                discovery: bool = False) -> None:
    """Обмеження безкоштовного тарифу; 402 підказує клієнтові запропонувати Premium."""
    plan = entitlements(db, user)
    if limit > plan.max_items:
        raise HTTPException(402, f"У безкоштовному тарифі доступно до {plan.max_items} фільмів у підбірці")
    if diversity is not None and not plan.diversity_control:
        raise HTTPException(402, "Керування різноманітністю доступне в Premium")
    if discovery and not plan.discovery:
        raise HTTPException(402, "Режим «Відкриття» доступний у Premium")
    if query and plan.mood_queries_per_day is not None:
        used = mood_queries_today(db, user)
        if query not in used and len(used) >= plan.mood_queries_per_day:
            raise HTTPException(402, f"Вичерпано {plan.mood_queries_per_day} описів настрою на сьогодні. "
                                     "Оберіть готовий намір або перейдіть на Premium")


@router.get("/recommendations")
def recommendations(
    limit: int = Query(12, ge=1, le=50),
    context: str | None = Query(None, description="Код наміру: uplifting, relax, thrill, …"),
    query: str | None = Query(None, max_length=300, description="Вільний опис настрою"),
    diversity: float | None = Query(None, ge=0, le=1, description="1 − λ для MMR"),
    exclude_watchlist: bool = False,
    discovery: bool = Query(False, description="Режим «Відкриття»: маловідомі фільми під ваш смак (Premium)"),
    # параметри «пісочниці» для дослідження впливу ваг
    alpha: float | None = Query(None, ge=0, le=5), beta: float | None = Query(None, ge=0, le=5),
    gamma: float | None = Query(None, ge=0, le=0.9), delta: float | None = Query(None, ge=0, le=10),
    kappa: float | None = Query(None, ge=0, le=100), adaptive: bool = True,
    log: bool = True,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    if context and context not in CONTEXT_BY_CODE:
        raise HTTPException(422, "Невідомий контекст")
    query = query.strip() if query else None
    _check_plan(db, user, limit=limit, query=query, diversity=diversity, discovery=discovery)
    t0 = time.perf_counter()
    detection, hints = None, None
    if query:
        detection = engine.classify_context(query)
        hints = detection["genre_hints"]
        context = context or detection["context"]
    override = {"alpha": alpha, "beta": beta, "gamma": gamma, "delta": delta, "kappa": kappa}
    out = engine.recommend(load_signals(db, user.id), context=context, limit=limit, diversity=diversity,
                           genre_hints=hints, weights_override=override, adaptive=adaptive,
                           exclude_watchlist=exclude_watchlist, discovery=discovery)
    latency = (time.perf_counter() - t0) * 1000
    rec_id = None
    if log or query:  # за описами настрою рахується денний ліміт тарифу
        entry = RecommendationLog(
            user_id=user.id, context=out["applied_context"], query_text=query, weights=out["weights"],
            items=[{"movie_id": i["id"], "rank": i["rank"], "score": i["score"], "components": i["components"]}
                   for i in out["items"]], latency_ms=latency)
        db.add(entry)
        if out["applied_context"]:
            db.add(InteractionEvent(user_id=user.id, event_type="context_select", context=out["applied_context"]))
        db.commit()
        rec_id = entry.id
    return to_plain({**out, "recommendation_id": rec_id, "latency_ms": round(latency, 1),
                     "detection": {"context": detection["context"], "confidence": round(detection["confidence"], 3),
                                   "genre_hints": hints} if detection else None})


class ContextIn(BaseModel):
    text_query: str = Field(min_length=2, max_length=300)


@router.post("/emotion-context")
def emotion_context(body: ContextIn):
    r = engine.classify_context(body.text_query)
    return to_plain({"detected_context": r["context"], "confidence": round(r["confidence"], 3),
                     "distribution": r["distribution"], "genre_hints": r["genre_hints"],
                     "model": "tfidf+sbert" if engine.encoder is not None else "tfidf"})

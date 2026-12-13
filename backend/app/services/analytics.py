"""Аналітика користувача: профіль смаку, поведінкові патерни, прогноз наміру.

Усі показники обчислюються «на льоту» з історії взаємодій і пояснюються
користувачеві текстовими інсайтами — прозорість моделі користувача.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ml import hybrid
from app.ml.emotions import CONTEXT_BY_CODE, CONTEXTS, EMOTIONS
from app.ml.user_model import (activity_matrix, emotion_fingerprint, intent_distribution, mainstreamness,
                               normalized_entropy, rating_style, time_slot)
from app.models import InteractionEvent, Rating, RecommendationLog, User
from app.services.engine import RecommendationEngine
from app.services.state import UserSignals

SLOT_NAMES = {"night": "ночами", "morning": "зранку", "afternoon": "вдень", "evening": "ввечері"}


def _pct(values: np.ndarray, x: float) -> float:
    return float((values < x).mean()) if len(values) else 0.5


def _loo_mae(engine: RecommendationEngine, idx: np.ndarray, r: np.ndarray, cap: int = 60) -> float | None:
    """Leave-one-out похибка прогнозу: наскільки точно модель передбачає оцінки цього користувача."""
    if len(idx) < 5:
        return None
    mf = engine.state.mf
    errs = []
    for j in range(min(len(idx), cap)):
        mask = np.arange(len(idx)) != j
        p, b = mf.fold_in(idx[mask], r[mask])
        pred = np.clip(mf.mu + b + mf.bi[idx[j]] + mf.Q[idx[j]] @ p, 0.5, 5)
        errs.append(abs(pred - r[j]))
    return round(float(np.mean(errs)), 3)


def user_analytics(db: Session, engine: RecommendationEngine, user: User, sig: UserSignals) -> dict:
    s = engine.state
    idx, r = engine.rated_arrays(sig)
    insights: list[str] = []

    # ---- стиль оцінювання
    style = rating_style(r, s.global_mean, s.global_std)
    hist_user = np.bincount(np.clip((r * 2).astype(int) - 1, 0, 9), minlength=10) if len(r) else np.zeros(10)
    hist_comm = s.hist.sum(0)
    if style["mean"] is not None and len(r) >= 5:
        pct = _pct(s.community_means, style["mean"])
        if pct < 0.35:
            insights.append(f"Ви оцінюєте суворіше, ніж {round((1 - pct) * 100)}% глядачів спільноти.")
        elif pct > 0.65:
            insights.append(f"Ви щедріші на оцінки, ніж {round(pct * 100)}% глядачів спільноти.")

    # ---- жанри
    _, _, _, affinity, _ = engine.user_profile(sig)
    genres = []
    for j, gid in enumerate(s.genre_ids):
        m = s.GM[idx, j] > 0 if len(idx) else np.array([], dtype=bool)
        genres.append({"id": gid, "name": s.genre_names[gid], "affinity": round(float(affinity[j]), 3),
                       "count": int(m.sum()), "avg_rating": round(float(r[m].mean()), 2) if m.any() else None,
                       "explicit": gid in sig.explicit_genres})
    genres.sort(key=lambda g: -g["affinity"])
    loved = [g["name"] for g in genres[:2] if g["affinity"] > 0.62]
    if loved:
        insights.append("Найсильніша схильність — до жанрів: " + " та ".join(loved).lower() + ".")
    disliked = [g for g in genres if g["affinity"] < 0.4 and g["count"] >= 2]
    if disliked:
        insights.append(f"Модель помітила, що {disliked[-1]['name'].lower()} вам зазвичай не заходить.")

    # ---- емоційний відбиток
    fp = emotion_fingerprint(s.emotions, idx, r)
    base = s.emotions.mean(0)
    emotions = [{"code": e.code, "name": e.name, "color": e.color, "user": round(float(fp[k]), 3),
                 "catalog": round(float(base[k]), 3)} for k, e in enumerate(EMOTIONS)]
    if fp.any():
        lift = fp - base
        k = int(np.argmax(lift))
        insights.append(f"У вподобаних фільмах емоція «{EMOTIONS[k].name.lower()}» виражена "
                        f"на {round(lift[k] / base[k] * 100)}% сильніше, ніж у середньому по каталогу.")

    # ---- різноманітність і мейнстрімність
    gcounts = s.GM[idx].sum(0) if len(idx) else np.zeros(len(s.genre_ids))
    entropy = normalized_entropy(gcounts)
    mainstream = mainstreamness(s.pop_percentile, idx)
    novelty = float(np.mean(-np.log2(np.maximum(s.popularity[idx], 1e-4)))) if len(idx) else None
    diversity = {"genre_entropy": round(entropy, 3), "mainstreamness": round(mainstream, 3),
                 "novelty_bits": round(novelty, 2) if novelty else None}
    if len(idx) >= 5:
        insights.append("Ваш смак " + ("широкий — ви дивитеся кіно різних жанрів." if entropy > 0.75 else
                                       "доволі сфокусований на кількох жанрах." if entropy < 0.55 else
                                       "збалансований між улюбленими та новими жанрами."))
        if mainstream > 0.8:
            insights.append("Ви переважно обираєте популярні хіти — спробуйте підвищити різноманітність видачі.")
        elif mainstream < 0.5:
            insights.append("Ви часто обираєте маловідоме кіно — справжній дослідник.")

    # ---- адаптивні ваги моделі для цього користувача
    cfg = engine.cfg
    curve = [{"n": n, **hybrid.adaptive_weights(cfg, n, n > 0, True)} for n in (0, 1, 2, 3, 5, 8, 12, 20, 30, 50, 80)]
    model = {"n_ratings": int(len(idx)),
             "weights_now": hybrid.adaptive_weights(cfg, len(idx), len(idx) > 0, True),
             "weights_curve": curve, "loo_mae": _loo_mae(engine, idx, r)}
    if model["loo_mae"] is not None:
        insights.append(f"Модель передбачає ваші оцінки з середньою похибкою {model['loo_mae']:.2f}★.")

    # ---- активність і контексти
    events = db.execute(select(InteractionEvent.event_type, InteractionEvent.context, InteractionEvent.created_at)
                        .where(InteractionEvent.user_id == user.id)).all()
    rating_times = db.scalars(select(Rating.created_at).where(Rating.user_id == user.id)).all()
    stamps = [e[2] for e in events] + list(rating_times)
    since = datetime.now() - timedelta(days=60)
    daily = Counter(t.date() for t in stamps if t >= since)
    days = [(since + timedelta(days=i)).date() for i in range(61)]
    ctx_hist = [(e[1], e[2].hour, e[2].weekday()) for e in events if e[0] == "context_select" and e[1]]
    usage = Counter(c for c, _, _ in ctx_hist)
    now = datetime.now()
    slot = time_slot(now.hour, now.weekday())
    dist = intent_distribution(ctx_hist, slot, [c.code for c in CONTEXTS])
    best = max(dist, key=dist.get)
    if ctx_hist:
        top_ctx = usage.most_common(1)[0][0]
        top_slot = Counter(time_slot(h, wd) for c, h, wd in ctx_hist if c == top_ctx).most_common(1)[0][0]
        day_kind, part = top_slot.split(":")
        insights.append(f"Найчастіше ви шукаєте «{CONTEXT_BY_CODE[top_ctx].name}» — переважно "
                        f"{'у вихідні' if day_kind == 'weekend' else 'у будні'} {SLOT_NAMES[part]}.")

    n_recs = db.scalar(select(func.count()).select_from(RecommendationLog).where(RecommendationLog.user_id == user.id))
    clicks = sum(1 for e in events if e[0] == "rec_click")

    return {
        "summary": {"ratings": int(len(idx)), "avg_rating": style["mean"], "watchlist": len(sig.watchlist_ids),
                    "hidden": len(sig.hidden_ids), "recommendation_sessions": n_recs, "rec_clicks": clicks},
        "rating_style": {**style, "histogram_user": hist_user.astype(int).tolist(),
                         "histogram_community": (hist_comm / hist_comm.sum()).round(4).tolist()},
        "genres": genres,
        "emotions": emotions,
        "diversity": diversity,
        "persona": engine.persona_for(sig),
        "model": model,
        "activity": {"matrix": activity_matrix(stamps),
                     "daily": [{"date": d.isoformat(), "count": daily.get(d, 0)} for d in days]},
        "contexts": {
            "usage": [{"code": c.code, "name": c.name, "count": usage.get(c.code, 0)} for c in CONTEXTS],
            "prediction": {"slot": slot, "code": best, "name": CONTEXT_BY_CODE[best].name,
                           "probability": round(dist[best], 3),
                           "distribution": {k: round(v, 3) for k, v in sorted(dist.items(), key=lambda x: -x[1])}},
        },
        "insights": insights,
    }


def taste_map(engine: RecommendationEngine, sig: UserSignals, n_background: int = 900) -> dict:
    """2D-карта простору фільмів (PCA від SBERT) з оціненими фільмами та рекомендаціями."""
    s = engine.state
    idx, r = engine.rated_arrays(sig)
    rated = {int(i): float(v) for i, v in zip(idx, r)}
    popular = np.argsort(-np.where(s.published, s.count, -1))
    bg = set(popular[:n_background].tolist()) | set(rated)
    recs = engine.recommend(sig, limit=12)["items"]
    rec_rows = {s.row_of[it["id"]] for it in recs}
    points = []
    for i in sorted(bg | rec_rows):
        m = s.meta[i]
        points.append({"id": m["id"], "x": round(float(s.coords[i, 0]), 3), "y": round(float(s.coords[i, 1]), 3),
                       "title": m["title"], "year": m["year"],
                       "genre": s.genre_names[m["genre_ids"][0]] if m["genre_ids"] else None,
                       "rating": rated.get(i), "recommended": i in rec_rows})
    centroid = None
    if len(idx):
        w = np.clip(r - 2.5, 0, None)
        if w.sum() > 0:
            c = (w @ s.coords[idx]) / w.sum()
            centroid = {"x": round(float(c[0]), 3), "y": round(float(c[1]), 3)}
    return {"points": points, "centroid": centroid}

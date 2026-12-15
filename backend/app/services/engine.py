"""Recommendation Engine — серце системи.

Утримує в пам'яті всі моделі та матриці ознак, щоб відповідати на запит
рекомендацій за десятки мілісекунд (NFR-01: ≤ 500 мс):

  * ембединги фільмів (SBERT), емоційні вектори, жанрова матриця;
  * моделі колаборативної фільтрації (iALS для ранжування, Biased MF для прогнозу оцінки);
  * класифікатор емоційного контексту (TF-IDF + SBERT);
  * сегментація користувачів спільноти (k-means) для «кіно-персон».

Стан (``EngineState``) будує модуль ``state``; при перенавчанні він атомарно
замінюється, тож запити ніколи не бачать напівоновлену модель.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Iterable
from dataclasses import replace

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.ml import hybrid
from app.ml.context_classifier import ContextClassifier
from app.ml.emotions import CONTEXT_BY_CODE, CONTEXTS, EMOTIONS, context_match
from app.ml.explain import build_explanation
from app.ml.sbert import SbertEncoder
from app.models import Rating
from app.services.state import EngineState, UserSignals, build_state, persona_features

log = logging.getLogger(__name__)

# Вага неявних сигналів у профілі смаку відносно центрованих оцінок
WATCHLIST_WEIGHT, HIDDEN_WEIGHT, DWELL_WEIGHT = 0.5, -1.0, 0.3
DWELL_FULL_SECONDS = 120.0
WATCHLIST_CONFIDENCE = 3.0  # еквівалент оцінки для iALS

# Груповий підбір: частка «найменш задоволеного» в агрегації (0 — просте середнє, 1 — least misery)
GROUP_MISERY_WEIGHT = 0.5
# Режим «Відкриття»: відкидається найпопулярніша чверть каталогу, решта штрафується за популярність
DISCOVERY_POPULAR_QUANTILE = 0.75
DISCOVERY_POPULARITY_PENALTY = 0.5


class RecommendationEngine:
    def __init__(self):
        self.cfg = hybrid.HybridConfig()
        self.state: EngineState | None = None
        self.encoder: SbertEncoder | None = None
        self.classifier = ContextClassifier()
        self._ratings_since_train = 0
        self._retrain_lock = threading.Lock()

    # ------------------------------------------------------------ lifecycle

    def startup(self, db: Session) -> None:
        self.state = build_state(db)
        self.classifier = ContextClassifier().fit()
        if settings.SBERT_ENABLED:
            threading.Thread(target=self._load_sbert, daemon=True).start()

    def _load_sbert(self) -> None:
        enc = SbertEncoder.load(settings.SBERT_MODEL_DIR)
        if enc is None:
            return
        self.classifier = ContextClassifier(encoder=enc).fit()
        self.encoder = enc
        log.info("SBERT loaded: semantic search and context ensemble enabled")

    @property
    def ready(self) -> bool:
        return self.state is not None

    # ------------------------------------------------------------ personas, onboarding

    def persona_for(self, sig: UserSignals) -> dict | None:
        s = self.state
        idx, r = self.rated_arrays(sig)
        if len(idx) < 3:
            return None
        mu, sd = s.persona_feature_stats
        z = (persona_features(s, idx, r) - mu) / sd
        d = ((s.persona_centers - z) ** 2).sum(1)
        j = int(np.argmin(d))
        affinity = np.exp(-d / d.mean())
        affinity /= affinity.sum()
        return {**s.persona_labels[j],
                "distribution": [{"id": k, "name": s.persona_labels[k]["name"], "p": round(float(affinity[k]), 3)}
                                 for k in np.argsort(-affinity)]}

    def onboarding_candidates(self) -> list[dict]:
        s = self.state
        return [self.card(s.row_of[mid]) for mid in s.onboarding if s.published[s.row_of[mid]]]

    # ------------------------------------------------------------ helpers

    def card(self, row: int) -> dict:
        s = self.state
        m = s.meta[row]
        return {"id": m["id"], "title": m["title"], "original_title": m["original_title"],
                "year": m["year"], "poster_path": m["poster_path"], "runtime": m["runtime"],
                "genres": [s.genre_names[g] for g in m["genre_ids"]],
                "rating_mean": round(float(s.mean[row]), 2), "rating_count": int(s.count[row])}

    def rated_arrays(self, sig: UserSignals) -> tuple[np.ndarray, np.ndarray]:
        s = self.state
        pairs = [(s.row_of[m], r) for m, r in zip(sig.rated_ids, sig.ratings) if m in s.row_of]
        if not pairs:
            return np.array([], dtype=int), np.array([])
        idx, r = zip(*pairs)
        return np.array(idx), np.array(r, dtype=float)

    def _user_mean(self, r: np.ndarray, shrink: float = 3.0) -> float:
        s = self.state
        return float((r.sum() + shrink * s.global_mean) / (len(r) + shrink))

    def user_profile(self, sig: UserSignals):
        """Вектор смаку з явних (оцінки) та неявних сигналів (список, приховані, час перегляду)."""
        s = self.state
        idx, r = self.rated_arrays(sig)
        centered = r - self._user_mean(r) if len(r) else r
        implicit = [(mid, WATCHLIST_WEIGHT) for mid in sig.watchlist_ids]
        implicit += [(mid, HIDDEN_WEIGHT) for mid in sig.hidden_ids]
        implicit += [(mid, min(sec / DWELL_FULL_SECONDS, 1.0) * DWELL_WEIGHT)
                     for mid, sec in sig.dwell.items() if mid not in sig.rated_ids]
        implicit = [(s.row_of[mid], w) for mid, w in implicit if mid in s.row_of]
        all_idx = np.concatenate([idx, [i for i, _ in implicit]]).astype(int)
        all_w = np.concatenate([centered, [w for _, w in implicit]])
        profile = hybrid.profile_vector(s.X, all_idx, all_w)
        explicit = np.zeros(len(s.genre_ids))
        for gid, w in sig.explicit_genres.items():
            if gid in s.genre_ids:
                explicit[s.genre_ids.index(gid)] = w
        affinity = hybrid.genre_affinity(s.GM, idx, centered, explicit)
        return idx, r, profile, affinity, len(all_idx)

    def _cf(self, idx: np.ndarray, r: np.ndarray, watchlist: Iterable[int] = ()):
        """Повертає (CF-складову iALS, прогноз оцінок явної MF, фактори p_u явної MF).

        Фільми зі списку перегляду — теж вияв інтересу, тому входять у fold-in iALS
        з нейтральною довірою ``WATCHLIST_CONFIDENCE``."""
        if len(idx) == 0:
            return None, None, None
        s = self.state
        rated = set(idx.tolist())
        extra = np.array([s.row_of[m] for m in watchlist if m in s.row_of and s.row_of[m] not in rated], dtype=int)
        cf = hybrid.standardize(s.ials.scores(s.ials.fold_in(
            np.concatenate([idx, extra]), np.concatenate([r, np.full(len(extra), WATCHLIST_CONFIDENCE)]))))
        p_u, b_u = s.mf.fold_in(idx, r)
        return cf, s.mf.predict_user(p_u, b_u), p_u

    def _neighbor_evidence(self, p_u: np.ndarray, row: int, k: int = 60) -> dict | None:
        s = self.state
        if p_u is None or not np.any(p_u):
            return None
        sims = s.P_community_norm @ (p_u / np.linalg.norm(p_u))
        top = set(s.community_rows[np.argsort(-sims)[:k]].tolist())
        lo, hi = s.R_items.indptr[row], s.R_items.indptr[row + 1]
        users, vals = s.R_items.indices[lo:hi], s.R_items.data[lo:hi]
        mask = np.array([u in top for u in users], dtype=bool)
        if mask.sum() == 0:
            return None
        return {"count": int(mask.sum()), "mean": round(float(vals[mask].mean()), 2)}

    # ------------------------------------------------------------ recommendations

    def recommend(self, sig: UserSignals, *, context: str | None = None, limit: int = 12,
                  diversity: float | None = None, genre_hints: list[int] | None = None,
                  weights_override: dict | None = None, adaptive: bool = True,
                  exclude_watchlist: bool = False, discovery: bool = False) -> dict:
        if limit <= 0:
            raise ValueError("limit must be positive")
        s = self.state
        cfg = self.cfg
        if weights_override:
            cfg = replace(cfg, **{k: v for k, v in weights_override.items() if v is not None})
        ctx = CONTEXT_BY_CODE.get(context) if context else None

        sc = self._score(sig, ctx, cfg, adaptive=adaptive, genre_hints=genre_hints)
        idx, r, profile, affinity, n_signals = sc["idx"], sc["r"], sc["profile"], sc["affinity"], sc["n_signals"]
        C, CF, E, pred, p_u, w, score = sc["C"], sc["CF"], sc["E"], sc["pred"], sc["p_u"], sc["w"], sc["score"]
        match = sc["match"]

        blocked = set(sig.rated_ids) | sig.hidden_ids | (sig.watchlist_ids if exclude_watchlist else set())
        mask = np.isin(s.movie_ids, list(blocked)) | ~s.published
        order_score = score  # у режимі «Відкриття» порядок змінюється, а показаний збіг — ні
        if discovery:
            order_score, popular = self._discovery(score)
            mask |= popular
        ranked_score = np.where(mask, -np.inf, order_score)
        order = np.argsort(-ranked_score)
        order = order[np.isfinite(ranked_score[order])]
        lam = cfg.mmr_lambda if diversity is None else 1.0 - diversity
        picked = hybrid.mmr_rerank(order, order_score, s.X, limit, lam)

        liked = idx[r >= max(4.0, self._user_mean(r))] if len(idx) else np.array([], dtype=int)
        liked_r = {int(i): float(v) for i, v in zip(idx, r)}
        affinity_rank = np.argsort(-affinity)
        top_genres = {s.genre_ids[j] for j in affinity_rank[:4] if affinity[j] > 0.6}

        items = []
        for rank, row in enumerate(picked, 1):
            neighbor = None
            if len(liked):
                sims = s.X[liked] @ s.X[row]
                j = int(np.argmax(sims))
                neighbor = {"movie_id": int(s.movie_ids[liked[j]]), "title": s.meta[liked[j]]["title"],
                            "rating": liked_r[int(liked[j])], "similarity": round(float(sims[j]), 3)}
            comps = {"content": float(C[row]),
                     "collaborative": float(CF[row]) if CF is not None else None,
                     "emotion": float(E[row]) if E is not None else None}
            matched = [s.genre_names[g] for g in s.meta[row]["genre_ids"] if g in top_genres]
            expl = build_explanation(
                weights=w, components=comps, quality=float(s.quality[row]),
                community={"mean": float(s.mean[row]), "count": int(s.count[row])},
                matched_genres=matched, liked_neighbor=neighbor,
                predicted_rating=float(pred[row]) if pred is not None else None,
                neighbor_evidence=self._neighbor_evidence(p_u, row) if p_u is not None else None,
                context=context if ctx else None, item_emotions=s.emotions[row])
            items.append({**self.card(row), "rank": rank, "score": round(float(score[row]), 4),
                          "match": round(float(match[row]), 4),
                          "components": {k: (round(v, 4) if v is not None else None) for k, v in comps.items()},
                          "emotions": self._emotion_dict(row, top=3), "explanation": expl})

        return {"items": items, "weights": {k: round(v, 4) for k, v in w.items()},
                "applied_context": context if ctx else None,
                "meta": {"n_ratings": int(len(idx)), "n_signals": int(n_signals),
                         "has_profile": profile is not None, "diversity_lambda": lam,
                         "adaptive": adaptive, "discovery": discovery}}

    def _score(self, sig: UserSignals, ctx, cfg: hybrid.HybridConfig, *, adaptive: bool = True,
               genre_hints: list[int] | None = None) -> dict:
        """Гібридна оцінка r̂ = α′C + β′CF + γE + δ′Q для всього каталогу та її складові."""
        s = self.state
        idx, r, profile, affinity, n_signals = self.user_profile(sig)
        g_scores = hybrid.genre_scores(s.GM, affinity)
        C, _ = hybrid.content_scores(s.X, profile, g_scores, n_signals, cfg.kappa_content)
        CF, pred, p_u = self._cf(idx, r, sig.watchlist_ids)
        E = hybrid.standardize(context_match(s.emotions, ctx)) if ctx else None
        w = hybrid.adaptive_weights(cfg, len(idx), CF is not None, ctx is not None, adaptive=adaptive)
        score = hybrid.combine(w, C, CF, E, s.quality)
        # Відсоток збігу для інтерфейсу: зважене середнє складових ∈ [0, 1] (ваги в сумі дають 1),
        # без підсилення жанрів-підказок, яке потрібне лише для порядку
        match = np.clip(score, 0.0, 1.0)
        if genre_hints:
            cols = [s.genre_ids.index(g) for g in genre_hints if g in s.genre_ids]
            if cols:
                score = score * (1 + 0.25 * (s.GM[:, cols].sum(1) > 0))
        return {"idx": idx, "r": r, "profile": profile, "affinity": affinity, "n_signals": n_signals,
                "C": C, "CF": CF, "E": E, "pred": pred, "p_u": p_u, "w": w, "score": score, "match": match}

    def _discovery(self, score: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Режим «Відкриття»: маловідомі фільми, які модель вважає влучними саме для користувача.

        Найпопулярніша чверть каталогу (за кількістю оцінок спільноти) виключається, решта
        отримує штраф, пропорційний стандартизованому log(1 + кількість оцінок)."""
        return hybrid.discovery_adjust(score, self.state.count, DISCOVERY_POPULAR_QUANTILE,
                                       DISCOVERY_POPULARITY_PENALTY)

    # ------------------------------------------------------------ group recommendations

    def recommend_group(self, members: list[tuple[str, UserSignals]], *, context: str | None = None,
                        limit: int = 12) -> dict:
        """Підбір для компанії за стратегією «середнє з урахуванням найменш задоволеного».

        Оцінки кожного учасника стандартизуються по каталогу (z-оцінки), після чого
        group = (1 − w)·mean(z) + w·min(z), w = GROUP_MISERY_WEIGHT. Мінімум не дає обрати
        фільм, який сподобається більшості, але зовсім не підійде комусь одному.
        Виключаються фільми, які хтось уже оцінив або приховав."""
        if not members:
            raise ValueError("members must not be empty")
        s = self.state
        ctx = CONTEXT_BY_CODE.get(context) if context else None
        blocked: set[int] = set()
        Z, preds = [], []
        for _, sig in members:
            sc = self._score(sig, ctx, self.cfg)
            Z.append(hybrid.zscore(sc["score"]))
            preds.append(sc["pred"])
            blocked |= set(sig.rated_ids) | sig.hidden_ids
        Z = np.vstack(Z)
        group = hybrid.group_aggregate(Z, GROUP_MISERY_WEIGHT)
        mask = np.isin(s.movie_ids, list(blocked)) | ~s.published
        ranked = np.where(mask, -np.inf, group)
        order = np.argsort(-ranked)
        order = order[np.isfinite(ranked[order])]
        picked = hybrid.mmr_rerank(order, group, s.X, limit, self.cfg.mmr_lambda)

        # Відповідність для учасника: процентиль і місце фільму в його власному рейтингу каталогу
        sorted_z = [np.sort(z[~mask]) for z in Z]
        items = []
        for rank, row in enumerate(picked, 1):
            fits = []
            for m, (name, _) in enumerate(members):
                below = int(np.searchsorted(sorted_z[m], Z[m, row], side="right"))
                fits.append({"name": name, "fit": round(below / max(len(sorted_z[m]), 1), 3),
                             "position": len(sorted_z[m]) - below + 1,
                             "predicted_rating": round(float(preds[m][row]), 2) if preds[m] is not None else None})
            items.append({**self.card(row), "rank": rank, "score": round(float(group[row]), 4),
                          "emotions": self._emotion_dict(row, top=3), "members": fits})
        return {"items": items, "applied_context": context if ctx else None,
                "strategy": {"name": "average_without_misery", "misery_weight": GROUP_MISERY_WEIGHT,
                             "members": len(members)}}

    def _emotion_dict(self, row: int, top: int | None = None) -> list[dict]:
        v = self.state.emotions[row]
        order = np.argsort(-v)[:top] if top else range(len(v))
        return [{"code": EMOTIONS[k].code, "name": EMOTIONS[k].name, "color": EMOTIONS[k].color,
                 "value": round(float(v[k]), 3)} for k in order]

    # ------------------------------------------------------------ movie-level

    def movie_insight(self, movie_id: int, sig: UserSignals | None) -> dict:
        s = self.state
        row = s.row_of[movie_id]
        out = {"emotions": self._emotion_dict(row), "rating_mean": round(float(s.mean[row]), 2),
               "rating_count": int(s.count[row]), "rating_histogram": s.hist[row].astype(int).tolist(),
               "contexts": sorted(({"code": c.code, "name": c.name,
                                    "match": round(float(context_match(s.emotions[row], c)), 3)} for c in CONTEXTS),
                                  key=lambda x: -x["match"])[:3],
               "prediction": None}
        if sig and sig.rated_ids:
            idx, r = self.rated_arrays(sig)
            _, pred, p_u = self._cf(idx, r)
            if pred is not None:
                out["prediction"] = {"rating": round(float(pred[row]), 2),
                                     "neighbors": self._neighbor_evidence(p_u, row)}
        return out

    def similar(self, movie_id: int, k: int = 12) -> list[dict]:
        """Схожість = 0.8·cos(SBERT) + 0.2·cos(емоції)."""
        s = self.state
        row = s.row_of[movie_id]
        e = s.emotions / np.linalg.norm(s.emotions, axis=1, keepdims=True)
        sim = 0.8 * (s.X @ s.X[row]) + 0.2 * (e @ e[row])
        sim = np.where(s.published, sim + 0.02 * s.quality, -np.inf)
        sim[row] = -np.inf
        order = [int(i) for i in np.argsort(-sim)[:k] if np.isfinite(sim[i])]
        return [{**self.card(i), "similarity": round(float(sim[i]), 3)} for i in order]

    def semantic_search(self, query: str, k: int = 40) -> list[tuple[int, float]]:
        if self.encoder is None:
            return []
        q = self.encoder.encode([query])[0].astype(np.float64)
        sim = self.state.X @ q
        order = np.argsort(-sim)[:k]
        return [(int(self.state.movie_ids[i]), float(sim[i])) for i in order if sim[i] > 0.25]

    def classify_context(self, text: str) -> dict:
        return self.classifier.predict(text)

    # ------------------------------------------------------------ updates

    def on_rating_changed(self, db: Session, movie_id: int) -> None:
        """Інкрементне оновлення статистики фільму; періодичне перенавчання CF."""
        s = self.state
        if movie_id in s.row_of:
            row = s.row_of[movie_id]
            vals = np.array(db.scalars(select(Rating.rating_value).where(Rating.movie_id == movie_id)).all())
            s.count[row] = len(vals)
            s.mean[row] = vals.mean() if len(vals) else 0.0
            s.hist[row] = np.bincount(np.clip((vals * 2).astype(int) - 1, 0, 9), minlength=10) if len(vals) else 0
        self._ratings_since_train += 1
        if self._ratings_since_train >= settings.RETRAIN_EVERY_N_RATINGS:
            self._ratings_since_train = 0
            threading.Thread(target=self.retrain, daemon=True).start()

    def sync_movie(self, movie_id: int, title: str, published: bool) -> None:
        """Модерація: зміни назви та публікації видно одразу, без перенавчання."""
        s = self.state
        if movie_id in s.row_of:
            row = s.row_of[movie_id]
            s.published[row] = published
            meta = s.meta[row]
            if title != meta["title"]:
                s.meta[row] = {**meta, "title": title, "search": f"{title.lower()} {meta['search']}"}

    def retrain(self) -> None:
        if not self._retrain_lock.acquire(blocking=False):
            return
        try:
            with SessionLocal() as db:
                self.state = build_state(db)
        except Exception:
            log.exception("Перенавчання не вдалося, працює попередня модель")
        finally:
            self._retrain_lock.release()


engine = RecommendationEngine()

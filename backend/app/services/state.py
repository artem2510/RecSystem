"""Стан рушія рекомендацій: матриці ознак, навчені моделі, статистики каталогу.

``build_state`` читає БД та артефакти пайплайну, навчає CF-моделі, сегментує
спільноту на «кіно-персони» і відбирає фільми для онбордингу. Об'єкт незмінний
за складом: після перенавчання рушій отримує новий екземпляр.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
from scipy import sparse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml import hybrid
from app.ml.emotions import EMOTION_CODES
from app.ml.mf import BiasedMF, IALSConfig, ImplicitALS, MFConfig
from app.ml.user_model import emotion_fingerprint, kmeans
from app.models import Genre, Movie, Rating, User

log = logging.getLogger(__name__)

PERSONA_BY_EMOTION = {
    "joy": ("Любитель легкого кіно", "Цінуєте гумор і позитив — кіно для вас передусім задоволення."),
    "tenderness": ("Романтик", "Вас приваблюють історії про почуття, стосунки та людське тепло."),
    "sadness": ("Цінитель драми", "Ви не боїтеся сильних емоцій і цінуєте глибокі життєві історії."),
    "fear": ("Шукач страху", "Жахи й моторошна атмосфера — ваша стихія."),
    "tension": ("Мисливець за адреналіном", "Динаміка, інтрига й напруга тримають вашу увагу найкраще."),
    "wonder": ("Мрійник", "Вас захоплюють вигадані світи, фантастика та епічні пригоди."),
    "inspiration": ("Ідеаліст", "Ви обираєте історії про силу волі, мрії та перемоги."),
    "calm": ("Споглядач", "Вам до вподоби неспішне, затишне й атмосферне кіно."),
    "contemplation": ("Інтелектуал", "Ви цінуєте кіно, що ставить питання й змушує думати."),
}
N_PERSONAS = 5


@dataclass
class UserSignals:
    """Усе, що система знає про користувача на момент запиту."""
    user_id: int
    rated_ids: list[int] = field(default_factory=list)
    ratings: list[float] = field(default_factory=list)
    explicit_genres: dict[int, float] = field(default_factory=dict)
    hidden_ids: set[int] = field(default_factory=set)
    watchlist_ids: set[int] = field(default_factory=set)
    dwell: dict[int, float] = field(default_factory=dict)  # movie_id → сумарний час на сторінці, с


@dataclass
class EngineState:
    movie_ids: np.ndarray
    row_of: dict[int, int]
    meta: list[dict]
    X: np.ndarray                 # SBERT-ембединги (n × d)
    emotions: np.ndarray          # n × 9
    coords: np.ndarray            # n × 2
    genre_ids: list[int]
    genre_names: dict[int, str]
    GM: np.ndarray                # n × G (бінарна)
    mf: BiasedMF                  # явна MF: прогноз оцінки в зірках (пояснення)
    ials: ImplicitALS             # iALS: колаборативна складова ранжування
    R_items: sparse.csr_matrix    # items × users (для доказів від «сусідів»)
    community_rows: np.ndarray    # рядки P користувачів спільноти
    community_means: np.ndarray   # середні оцінки користувачів спільноти (для перцентилів)
    P_community_norm: np.ndarray
    count: np.ndarray
    mean: np.ndarray
    hist: np.ndarray              # n × 10 (розподіл оцінок по півзірках)
    popularity: np.ndarray        # частка користувачів, що оцінили фільм
    pop_percentile: np.ndarray
    quality: np.ndarray
    published: np.ndarray         # маска фільмів, дозволених до показу
    global_mean: float
    global_std: float
    n_users: int
    n_ratings: int
    persona_centers: np.ndarray
    persona_labels: list[dict]
    persona_feature_stats: tuple[np.ndarray, np.ndarray]
    onboarding: list[int]
    trained_at: datetime
    train_seconds: float


def build_state(db: Session) -> EngineState:
    t0 = time.perf_counter()
    f = np.load(settings.ARTIFACTS_DIR / "features.npz")
    movies = {m.id: m for m in db.scalars(select(Movie))}
    keep = np.array([i for i, mid in enumerate(f["movie_ids"]) if int(mid) in movies])
    movie_ids = f["movie_ids"][keep].astype(int)
    row_of = {int(m): i for i, m in enumerate(movie_ids)}
    X = f["sbert"][keep].astype(np.float64)
    emotions = f["emotions"][keep].astype(np.float64)
    coords = f["coords"][keep].astype(np.float64)

    genres = list(db.scalars(select(Genre).order_by(Genre.id)))
    genre_ids = [g.id for g in genres]
    gcol = {g: j for j, g in enumerate(genre_ids)}
    GM = np.zeros((len(movie_ids), len(genre_ids)))
    meta = []
    for i, mid in enumerate(movie_ids):
        m = movies[int(mid)]
        gids = [g.id for g in m.genres]
        for g in gids:
            GM[i, gcol[g]] = 1
        meta.append({"id": m.id, "title": m.title, "original_title": m.original_title,
                     "year": m.release_year, "poster_path": m.poster_path,
                     "runtime": m.runtime, "genre_ids": gids,
                     "search": " ".join(filter(None, [m.title, m.title_en, m.original_title])).lower()})

    rows = db.execute(select(Rating.user_id, Rating.movie_id, Rating.rating_value)).all()
    rows = [r for r in rows if r[1] in row_of]
    uids = sorted({r[0] for r in rows})
    user_row = {u: i for i, u in enumerate(uids)}
    ui = np.array([user_row[r[0]] for r in rows])
    ii = np.array([row_of[r[1]] for r in rows])
    rv = np.array([r[2] for r in rows], dtype=float)
    n_items = len(movie_ids)

    mf = BiasedMF(MFConfig()).fit(ui, ii, rv, len(uids), n_items)
    ials = ImplicitALS(IALSConfig()).fit(ui, ii, rv, len(uids), n_items)

    count = np.bincount(ii, minlength=n_items).astype(float)
    sums = np.bincount(ii, weights=rv, minlength=n_items)
    mean = np.divide(sums, count, out=np.zeros(n_items), where=count > 0)
    hist = np.zeros((n_items, 10))
    np.add.at(hist, (ii, np.clip((rv * 2).astype(int) - 1, 0, 9)), 1)
    popularity = count / max(len(uids), 1)
    pop_percentile = np.argsort(np.argsort(count)) / max(n_items - 1, 1)
    R_items = sparse.csr_matrix((rv, (ii, ui)), shape=(n_items, len(uids)))

    community = {u for u in db.scalars(select(User.id).where(User.is_community.is_(True)))}
    community_rows = np.array([user_row[u] for u in uids if u in community], dtype=int)
    Pc = mf.P[community_rows]
    P_community_norm = Pc / np.maximum(np.linalg.norm(Pc, axis=1, keepdims=True), 1e-9)

    state = EngineState(
        movie_ids=movie_ids, row_of=row_of, meta=meta, X=X, emotions=emotions, coords=coords,
        genre_ids=genre_ids, genre_names={g.id: g.name for g in genres}, GM=GM, mf=mf, ials=ials,
        R_items=R_items, community_rows=community_rows,
        P_community_norm=P_community_norm,
        community_means=(np.bincount(ui, weights=rv, minlength=len(uids))
                         / np.maximum(np.bincount(ui, minlength=len(uids)), 1))[community_rows],
        count=count, mean=mean, hist=hist,
        popularity=popularity, pop_percentile=pop_percentile,
        quality=hybrid.bayesian_quality(mean, count),
        published=np.array([movies[int(m)].is_published for m in movie_ids]), global_mean=float(rv.mean()),
        global_std=float(rv.std()), n_users=len(uids), n_ratings=len(rv),
        persona_centers=np.zeros((0, 0)), persona_labels=[], persona_feature_stats=(np.zeros(0), np.ones(0)),
        onboarding=[], trained_at=datetime.now(), train_seconds=0.0,
    )
    _fit_personas(state, ui, ii, rv, community_rows)
    state.onboarding = _onboarding_items(state)
    state.train_seconds = time.perf_counter() - t0
    log.info("Engine built: %d items, %d users, %d ratings in %.1fs",
             n_items, len(uids), len(rv), state.train_seconds)
    return state


def persona_features(s: EngineState, idx: np.ndarray, ratings: np.ndarray) -> np.ndarray:
    fp = emotion_fingerprint(s.emotions, idx, ratings) - s.emotions.mean(0)
    w = np.clip(ratings - 2.5, 0, None)
    g = (w @ s.GM[idx]) if len(idx) else np.zeros(s.GM.shape[1])
    g = g / g.sum() if g.sum() > 0 else g
    return np.concatenate([fp, g])


def _fit_personas(s: EngineState, ui, ii, rv, community_rows) -> None:
    feats = []
    for r in community_rows:
        m = ui == r
        feats.append(persona_features(s, ii[m], rv[m]))
    F = np.array(feats)
    mu, sd = F.mean(0), F.std(0) + 1e-9
    centers, labels = kmeans((F - mu) / sd, N_PERSONAS, n_init=10, seed=3)
    out, used = [], set()
    for j in range(N_PERSONAS):
        lift = (centers[j] * sd + mu)[: len(EMOTION_CODES)]
        code = next(EMOTION_CODES[k] for k in np.argsort(-lift) if EMOTION_CODES[k] not in used)
        used.add(code)
        name, desc = PERSONA_BY_EMOTION[code]
        genre_part = (centers[j] * sd + mu)[len(EMOTION_CODES):]
        top_g = [s.genre_names[s.genre_ids[k]] for k in np.argsort(-genre_part)[:3]]
        out.append({"id": j, "code": code, "name": name, "description": desc,
                    "share": round(float((labels == j).mean()), 3), "top_genres": top_g})
    s.persona_centers, s.persona_labels, s.persona_feature_stats = centers, out, (mu, sd)


def _onboarding_items(s: EngineState, n: int = 30) -> list[int]:
    """Активне навчання для холодного старту (Rashid et al., 2002):
    фільми з високим добутком log(популярності) × ентропії оцінок —
    їх, найімовірніше, бачили, а оцінка найбільше розрізняє смаки.
    Підсписок диверсифікується MMR, щоб охопити різні жанри."""
    p = s.hist / np.maximum(s.hist.sum(1, keepdims=True), 1)
    entropy = -(p * np.log(np.where(p > 0, p, 1.0))).sum(1)
    score = np.log1p(s.count) * entropy * (s.count >= 40)
    order = np.argsort(-score)
    picked = hybrid.mmr_rerank(order, score / max(score.max(), 1e-9), s.X, n, lam=0.6, pool_factor=4)
    return [int(s.movie_ids[i]) for i in picked]

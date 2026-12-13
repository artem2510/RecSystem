"""Стенд для офлайн-експериментів: дані, поділ вибірки, навчання моделей, оцінювання ранжування.

Протокол (без витоку тестових даних у підбір параметрів):

  * оцінки кожного користувача діляться 80/20 на train/test (seed = 42);
  * train додатково ділиться 80/20 на fit/val — усі гіперпараметри обираються лише на val;
  * користувачів холодного старту (80 валідаційних і 120 тестових) вилучено з навчання CF;
    валідаційних користувачів також вилучено зі списку, на якому рахуються тестові метрики.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict

import numpy as np

from app.ml import hybrid, metrics
from app.ml.emotions import ViewingContext, context_match
from app.ml.mf import BiasedMF, IALSConfig, ImplicitALS, MFConfig
from pipeline.paths import ARTIFACTS_DIR, RAW_DIR

SEED = 42
KS = (5, 10, 20)
COLD_NS = [0, 1, 2, 3, 5, 10, 20, 40]
PROFILE_POOL = 40  # перші 40 оцінок — пул профілю, решта — фіксований тест

CFG = hybrid.HybridConfig()
# Ваги зі звіту з переддипломної практики: α = 0.45 (контент), β = 0.35 (CF), γ = 0.20 (емоції), без пріору;
# без обраного наміру емоційної складової немає, тож α і β нормуються на свою суму (0.5625 і 0.4375)
REPORT_CFG = hybrid.HybridConfig(alpha=0.45, beta=0.35, gamma=0.20, delta=0.0)
# абляція: контентна вага не згасає (найкраща конфігурація для цього випадку за E9)
CONST_ALPHA_CFG = hybrid.HybridConfig(alpha=0.1, delta=4.0, kappa=1.0, kappa_prior=1.0, kappa_alpha=None)

METHODS = {
    "popularity": ("Популярність", {}),
    "cbf_lsa": ("CBF (TF-IDF + LSA)", {}),
    "cbf_sbert": ("CBF (Sentence-BERT)", {}),
    "mf_explicit": ("CF: MF явних оцінок", {}),
    "ials": ("CF: iALS (неявний відгук)", {}),
    "hybrid_report": ("Гібрид: ваги звіту (0.45/0.35)", {"cfg": REPORT_CFG, "adaptive": False}),
    "hybrid_const_alpha": ("Гібрид: адаптивні β, δ; стала α", {"cfg": CONST_ALPHA_CFG}),
    "hybrid_adaptive": ("Гібрид: адаптивні ваги", {}),
    "hybrid_mmr": ("Гібрид: адаптивні ваги + MMR", {"mmr": CFG.mmr_lambda}),
}


# ---------------------------------------------------------------- data

class Data:
    def __init__(self):
        f = np.load(ARTIFACTS_DIR / "features.npz")
        self.movie_ids = f["movie_ids"].astype(int)
        self.row = {m: i for i, m in enumerate(self.movie_ids)}
        self.sbert = f["sbert"].astype(np.float64)
        self.lsa = f["lsa"].astype(np.float64)
        self.emotions = f["emotions"].astype(np.float64)
        self.emo_text = f["emo_text"]
        self.emo_prior = f["emo_prior"]
        catalog = json.loads((ARTIFACTS_DIR / "catalog.json").read_text(encoding="utf-8"))
        genres = sorted({g for m in catalog for g in m["genre_ids"]})
        self.GM = np.zeros((len(self.movie_ids), len(genres)))
        for m in catalog:
            for g in m["genre_ids"]:
                self.GM[self.row[m["ml_id"]], genres.index(g)] = 1
        by_user = defaultdict(list)
        with open(RAW_DIR / "ratings.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                mid = int(r["movieId"])
                if mid in self.row:
                    by_user[int(r["userId"])].append((self.row[mid], float(r["rating"])))
        self.by_user = dict(by_user)
        self.users = sorted(by_user)
        self.n_items = len(self.movie_ids)

    def tags(self) -> dict[int, set[str]]:
        """Теги спільноти MovieLens: рядок фільму → множина тегів у нижньому регістрі."""
        tags = defaultdict(set)
        with open(RAW_DIR / "tags.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                mid = int(r["movieId"])
                if mid in self.row:
                    tags[self.row[mid]].add(r["tag"].strip().lower())
        return dict(tags)


def split(ratings_by_user: dict, frac: float = 0.8, seed: int = SEED) -> tuple[dict, dict]:
    """Випадковий поділ оцінок кожного користувача на дві частини."""
    rng = np.random.default_rng(seed)
    first, second = {}, {}
    for u in sorted(ratings_by_user):
        rs = ratings_by_user[u]
        perm = rng.permutation(len(rs))
        cut = int(round(len(rs) * frac))
        first[u] = [rs[i] for i in perm[:cut]]
        second[u] = [rs[i] for i in perm[cut:]]
    return first, second


def to_arrays(ratings: list[tuple[int, float]]) -> tuple[np.ndarray, np.ndarray]:
    return np.array([i for i, _ in ratings], dtype=int), np.array([r for _, r in ratings], dtype=float)


def graded_gains(ratings: list[tuple[int, float]]) -> dict[int, float]:
    return {i: r - 3 for i, r in ratings if r >= 3.5}


def _triples(train: dict, users: list[int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rows = [(k, i, r) for k, u in enumerate(users) for i, r in train[u]]
    ui, ii, rv = zip(*rows)
    return np.array(ui), np.array(ii), np.array(rv, dtype=float)


def fit_mf(data: Data, train: dict, users: list[int], cfg: MFConfig | None = None) -> BiasedMF:
    return BiasedMF(cfg or MFConfig()).fit(*_triples(train, users), len(users), data.n_items)


def fit_ials(data: Data, train: dict, users: list[int], cfg: IALSConfig | None = None) -> ImplicitALS:
    return ImplicitALS(cfg or IALSConfig()).fit(*_triples(train, users), len(users), data.n_items)


# ---------------------------------------------------------------- scorer

class Scorer:
    """Моделі, навчені на частині оцінок, та ранжування каталогу для одного користувача."""

    def __init__(self, data: Data, train: dict, users: list[int], ials_cfg: IALSConfig | None = None):
        _, ii, rv = _triples(train, users)
        self.d = data
        self.mf = fit_mf(data, train, users)
        self.ials = fit_ials(data, train, users, ials_cfg)
        self.count = np.bincount(ii, minlength=data.n_items).astype(float)
        self.mean = np.divide(np.bincount(ii, weights=rv, minlength=data.n_items), self.count,
                              out=np.zeros(data.n_items), where=self.count > 0)
        self.quality = hybrid.bayesian_quality(self.mean, self.count)
        self.pop = self.count / len(users)
        self.gmean = float(rv.mean())

    def content(self, idx: np.ndarray, r: np.ndarray, vecs: np.ndarray) -> np.ndarray:
        user_mean = (r.sum() + 3 * self.gmean) / (len(r) + 3)
        centered = r - user_mean
        profile = hybrid.profile_vector(vecs, idx, centered)
        g = hybrid.genre_scores(self.d.GM, hybrid.genre_affinity(self.d.GM, idx, centered))
        return hybrid.content_scores(vecs, profile, g, len(idx), CFG.kappa_content)[0]

    def cf_implicit(self, idx: np.ndarray, r: np.ndarray) -> np.ndarray | None:
        if len(idx) == 0:
            return None
        return hybrid.standardize(self.ials.scores(self.ials.fold_in(idx, r)))

    def scores(self, method: str, idx: np.ndarray, r: np.ndarray, cfg: hybrid.HybridConfig = CFG,
               adaptive: bool = True, context: ViewingContext | None = None) -> np.ndarray:
        if method == "popularity":
            return self.count
        if method == "cbf_lsa":
            return self.content(idx, r, self.d.lsa)
        if method == "cbf_sbert":
            return self.content(idx, r, self.d.sbert)
        if method == "mf_explicit":
            return self.mf.predict_user(*self.mf.fold_in(idx, r))
        CF = self.cf_implicit(idx, r)
        if method == "ials":
            return self.count if CF is None else CF
        E = hybrid.standardize(context_match(self.d.emotions, context)) if context else None
        w = hybrid.adaptive_weights(cfg, len(idx), CF is not None, context is not None, adaptive=adaptive)
        return hybrid.combine(w, self.content(idx, r, self.d.sbert), CF, E, self.quality)

    def rank(self, method: str, idx: np.ndarray, r: np.ndarray, k: int, mmr: float = 1.0, **kw) -> list[int]:
        s = exclude(self.scores("hybrid" if method.startswith("hybrid") else method, idx, r, **kw), idx)
        order = np.argsort(-s)
        if mmr < 1.0:
            return hybrid.mmr_rerank(order, np.where(np.isfinite(s), s, 0), self.d.sbert, k, mmr)
        return list(order[:k])


def exclude(scores: np.ndarray, idx: np.ndarray) -> np.ndarray:
    s = scores.astype(float).copy()
    s[idx] = -np.inf
    return s


def ndcg10(scores: np.ndarray, excluded: np.ndarray, gains: dict[int, float]) -> float:
    return metrics.ndcg_at_k(list(np.argsort(-exclude(scores, excluded))[:10]), gains, 10)


def evaluate_users(scorer: Scorer, users, train, test, method: str, kmax: int = 20, **kw) -> dict:
    """Метрики ранжування, усереднені за користувачами з хоча б одним релевантним прихованим фільмом."""
    per_user = defaultdict(list)
    recommended: set[int] = set()
    ild, nov = [], []
    for u in users:
        rel = {i for i, r in test[u] if r >= 4.0}
        if not rel:
            continue
        gains = graded_gains(test[u])
        ranked = scorer.rank(method, *to_arrays(train[u]), kmax, **kw)
        for k in KS:
            per_user[f"precision@{k}"].append(metrics.precision_at_k(ranked, rel, k))
            per_user[f"recall@{k}"].append(metrics.recall_at_k(ranked, rel, k))
            per_user[f"ndcg@{k}"].append(metrics.ndcg_at_k(ranked, gains, k))
            per_user[f"map@{k}"].append(metrics.average_precision(ranked, rel, k))
            per_user[f"hit@{k}"].append(metrics.hit_rate(ranked, rel, k))
        recommended.update(ranked[:10])
        ild.append(metrics.intra_list_diversity(ranked[:10], scorer.d.sbert))
        nov.append(metrics.novelty(ranked[:10], np.maximum(scorer.pop, 1e-4)))
    summary = {k: float(np.mean(v)) for k, v in per_user.items()}
    summary.update({"coverage@10": len(recommended) / scorer.d.n_items, "ild@10": float(np.mean(ild)),
                    "novelty@10": float(np.mean(nov)), "n_users": len(per_user["ndcg@10"])})
    return {"summary": summary, "ndcg10_per_user": np.array(per_user["ndcg@10"])}


# ---------------------------------------------------------------- scenarios

class ColdStartBench:
    """Імітація нових користувачів: їхні оцінки виключено з навчання CF,
    профіль — перші n оцінок з випадкової перестановки, тест — оцінки поза пулом.
    CF навчається лише на train-частині решти користувачів."""

    def __init__(self, data: Data, train: dict, n_val: int = 80, n_test: int = 120):
        rng = np.random.default_rng(SEED)
        eligible = [u for u in data.users if len(data.by_user[u]) >= 60]
        chosen = rng.choice(eligible, size=n_val + n_test, replace=False).tolist()
        self.val, self.test = chosen[:n_val], chosen[n_val:]
        cold = set(chosen)
        self.scorer = Scorer(data, train, [u for u in data.users if u not in cold])
        self.data = data
        self._cache: dict = {}

    def _case(self, u: int, n: int):
        key = (u, n)
        if key not in self._cache:
            rs = self.data.by_user[u]
            perm = np.random.default_rng(u).permutation(len(rs))
            idx, rv = to_arrays([rs[i] for i in perm[:n]])
            seen, _ = to_arrays([rs[i] for i in perm[:PROFILE_POOL]])
            gains = graded_gains([rs[i] for i in perm[PROFILE_POOL:]])
            sc = self.scorer
            self._cache[key] = (gains, seen, sc.content(idx, rv, self.data.sbert), sc.cf_implicit(idx, rv))
        return self._cache[key]

    def per_user(self, users, n: int, method: str, cfg=CFG, adaptive=True) -> np.ndarray:
        """NDCG@10 кожного користувача за n відомих оцінок."""
        vals, sc = [], self.scorer
        for u in users:
            gains, seen, C, CF = self._case(u, n)
            if not gains:
                continue
            if method == "popularity" or (method == "ials" and CF is None):
                s = sc.count
            elif method == "cbf_sbert":
                s = C
            elif method == "ials":
                s = CF
            else:
                w = hybrid.adaptive_weights(cfg, n, CF is not None, False, adaptive=adaptive)
                s = hybrid.combine(w, C, CF, None, sc.quality)
            vals.append(ndcg10(s, seen, gains))
        return np.array(vals)

    def curve(self, users, method: str, **kw) -> list[float]:
        return [float(self.per_user(users, n, method, **kw).mean()) for n in COLD_NS]


class WarmValidation:
    """«Теплий» валідаційний сценарій: навчання на fit, оцінювання на val (обидва — частини train)."""

    def __init__(self, scorer: Scorer, users, fit: dict, val: dict):
        self.quality = scorer.quality
        self.cases = []
        for u in users:
            gains = graded_gains(val[u])
            if gains:
                idx, rv = to_arrays(fit[u])
                self.cases.append((idx, gains, scorer.content(idx, rv, scorer.d.sbert), scorer.cf_implicit(idx, rv)))

    def ndcg(self, cfg: hybrid.HybridConfig) -> float:
        vals = []
        for idx, gains, C, CF in self.cases:
            w = hybrid.adaptive_weights(cfg, len(idx), True, False)
            vals.append(ndcg10(hybrid.combine(w, C, CF, None, self.quality), idx, gains))
        return float(np.mean(vals))

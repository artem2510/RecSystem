"""Метрики якості ранжування та прогнозування.

NDCG@K (Järvelin & Kekäläinen, 2002):
    DCG@K = Σ_{j=1..K} (2^{rel_j} − 1) / log₂(j + 1),   NDCG@K = DCG@K / IDCG@K
"""
from __future__ import annotations

import numpy as np


def precision_at_k(ranked: list[int], relevant: set[int], k: int) -> float:
    return sum(1 for i in ranked[:k] if i in relevant) / k


def recall_at_k(ranked: list[int], relevant: set[int], k: int) -> float:
    if not relevant:
        return 0.0
    return sum(1 for i in ranked[:k] if i in relevant) / len(relevant)


def ndcg_at_k(ranked: list[int], gains: dict[int, float], k: int) -> float:
    """``gains`` — релевантність предметів (напр., оцінка − 3 для оцінок ≥ 3.5)."""
    dcg = sum((2 ** gains.get(i, 0.0) - 1) / np.log2(r + 2) for r, i in enumerate(ranked[:k]))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / np.log2(r + 2) for r, g in enumerate(ideal))
    return dcg / idcg if idcg > 0 else 0.0


def average_precision(ranked: list[int], relevant: set[int], k: int) -> float:
    hits, total = 0, 0.0
    for r, i in enumerate(ranked[:k], 1):
        if i in relevant:
            hits += 1
            total += hits / r
    return total / min(len(relevant), k) if relevant else 0.0


def hit_rate(ranked: list[int], relevant: set[int], k: int) -> float:
    return float(any(i in relevant for i in ranked[:k]))


def intra_list_diversity(ranked: list[int], item_vecs: np.ndarray) -> float:
    """ILD: середня косинусна відстань між парами рекомендованих предметів."""
    if len(ranked) < 2:
        return 0.0
    V = item_vecs[ranked]
    S = V @ V.T
    n = len(ranked)
    return float(1 - (S.sum() - np.trace(S)) / (n * (n - 1)))


def novelty(ranked: list[int], popularity: np.ndarray) -> float:
    """Середня self-information −log₂ p(i), p(i) — частка користувачів, що оцінили i."""
    p = np.clip(popularity[ranked], 1e-9, 1)
    return float(np.mean(-np.log2(p)))


def rmse(pred: np.ndarray, true: np.ndarray) -> float:
    return float(np.sqrt(np.mean((pred - true) ** 2)))


def mae(pred: np.ndarray, true: np.ndarray) -> float:
    return float(np.mean(np.abs(pred - true)))


def roc_auc(scores: np.ndarray, labels: np.ndarray) -> float:
    """AUC через статистику Манна–Уітні."""
    pos = scores[labels == 1]
    neg = scores[labels == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    order = np.argsort(np.concatenate([pos, neg]))
    ranks = np.empty(len(order))
    ranks[order] = np.arange(1, len(order) + 1)
    # усереднення рангів для зв'язаних значень
    allv = np.concatenate([pos, neg])
    for v in np.unique(allv):
        m = allv == v
        if m.sum() > 1:
            ranks[m] = ranks[m].mean()
    return float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def holm(p_values: dict[str, float]) -> dict[str, float]:
    """Поправка Голма — Бонферроні на множинні порівняння: скориговані p-значення."""
    adjusted, running = {}, 0.0
    m = len(p_values)
    for i, (key, p) in enumerate(sorted(p_values.items(), key=lambda kv: kv[1])):
        running = max(running, min(1.0, (m - i) * p))
        adjusted[key] = running
    return adjusted


def bootstrap_ci(diff: np.ndarray, n_boot: int = 2000, level: float = 0.95, seed: int = 0) -> tuple[float, float]:
    """Довірчий інтервал середнього (перцентильний бутстреп)."""
    rng = np.random.default_rng(seed)
    means = diff[rng.integers(0, len(diff), (n_boot, len(diff)))].mean(axis=1)
    tail = (1 - level) / 2 * 100
    return float(np.percentile(means, tail)), float(np.percentile(means, 100 - tail))

"""Моделювання користувача: аналітика смаку, сегментація, прогноз наміру.

Функції тут — чисті обчислення над масивами; доступ до БД виконує сервісний шар.
"""
from __future__ import annotations

from collections import Counter

import numpy as np

# ------------------------------------------------------------ taste metrics


def emotion_fingerprint(emotions: np.ndarray, idx: np.ndarray, ratings: np.ndarray) -> np.ndarray:
    """Емоційний відбиток: середній емоційний вектор фільмів, зважений
    перевищенням оцінки над нейтральною (2.5★)."""
    if len(idx) == 0:
        return np.zeros(emotions.shape[1])
    w = np.clip(ratings - 2.5, 0, None)
    if w.sum() == 0:
        return np.zeros(emotions.shape[1])
    return (w @ emotions[idx]) / w.sum()


def normalized_entropy(counts: np.ndarray) -> float:
    """Нормалізована ентропія Шеннона H(p)/log(n) — різноманітність смаку."""
    counts = counts[counts > 0]
    if len(counts) <= 1:
        return 0.0
    p = counts / counts.sum()
    return float(-(p * np.log(p)).sum() / np.log(len(p)))


def mainstreamness(pop_percentile: np.ndarray, idx: np.ndarray) -> float:
    """Середній перцентиль популярності оцінених фільмів (0 — нішеві, 1 — хіти)."""
    return float(pop_percentile[idx].mean()) if len(idx) else 0.5


def rating_style(ratings: np.ndarray, global_mean: float, global_std: float) -> dict:
    if len(ratings) == 0:
        return {"mean": None, "std": None, "strictness": None}
    m = float(ratings.mean())
    return {
        "mean": round(m, 2),
        "std": round(float(ratings.std()), 2),
        # z-оцінка: < 0 — користувач оцінює суворіше за спільноту
        "strictness": round((m - global_mean) / global_std, 2),
    }


# ------------------------------------------------------------ clustering


def kmeans(X: np.ndarray, k: int, iters: int = 100, seed: int = 0, n_init: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """k-means з ініціалізацією k-means++ (Arthur & Vassilvitskii, 2007).

    Виконується ``n_init`` перезапусків; обирається розв'язок з найменшою
    інерцією (сумою квадратів відстаней до центрів)."""
    best = None
    for r in range(n_init):
        C, labels = _kmeans_once(X, k, iters, seed + r)
        inertia = ((X - C[labels]) ** 2).sum()
        if best is None or inertia < best[0]:
            best = (inertia, C, labels)
    return best[1], best[2]


def _kmeans_once(X: np.ndarray, k: int, iters: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    centers = [X[rng.integers(len(X))]]
    for _ in range(1, k):
        d2 = np.min(((X[:, None, :] - np.array(centers)[None]) ** 2).sum(-1), axis=1)
        centers.append(X[rng.choice(len(X), p=d2 / d2.sum())])
    C = np.array(centers)
    labels = np.zeros(len(X), dtype=int)
    for _ in range(iters):
        d = ((X[:, None, :] - C[None]) ** 2).sum(-1)
        new = d.argmin(1)
        if np.array_equal(new, labels) and _ > 0:
            break
        labels = new
        for j in range(k):
            if (labels == j).any():
                C[j] = X[labels == j].mean(0)
    return C, labels


def pca(X: np.ndarray, n_components: int = 2) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """PCA через SVD. Повертає (проекції, компоненти, середнє)."""
    mean = X.mean(0)
    U, S, Vt = np.linalg.svd(X - mean, full_matrices=False)
    comps = Vt[:n_components]
    return (X - mean) @ comps.T, comps, mean


# ------------------------------------------------------------ intent prediction

DAYPARTS = [("night", 0, 6), ("morning", 6, 12), ("afternoon", 12, 18), ("evening", 18, 24)]


def time_slot(hour: int, weekday: int) -> str:
    part = next(name for name, lo, hi in DAYPARTS if lo <= hour < hi)
    return f"{'weekend' if weekday >= 5 else 'weekday'}:{part}"


def intent_distribution(history: list[tuple[str, int, int]], slot: str, contexts: list[str],
                        alpha: float = 1.0, slot_weight: float = 3.0) -> dict[str, float]:
    """Прогноз наміру P(c | слот часу) з історії вибору контекстів.

    Згладжена оцінка: P(c|s) ∝ n(c,s)·w + n(c) + α — поєднує частоти
    у поточному слоті (вища вага) із загальними звичками користувача
    та адитивним згладжуванням Лапласа.
    """
    total = Counter(c for c, _, _ in history)
    in_slot = Counter(c for c, h, wd in history if time_slot(h, wd) == slot)
    raw = {c: in_slot[c] * slot_weight + total[c] + alpha for c in contexts}
    z = sum(raw.values())
    return {c: v / z for c, v in raw.items()}


def activity_matrix(timestamps: list) -> list[list[int]]:
    """Матриця активності 7 × 24 (день тижня × година)."""
    m = [[0] * 24 for _ in range(7)]
    for ts in timestamps:
        m[ts.weekday()][ts.hour] += 1
    return m

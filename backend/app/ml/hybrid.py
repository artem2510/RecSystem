"""Гібридне ранжування з адаптивними вагами та диверсифікацією.

Підсумкова оцінка релевантності фільму i для користувача u у контексті c:

    r̂(u,i,c) = α'·C(u,i) + β'·CF(u,i) + γ'·E(i,c) + δ'·Q(i)

де C — контентна схожість, CF — колаборативна оцінка (iALS), E — емоційна
відповідність контексту, Q — пріор якості й популярності.

Адаптивні ваги (розвиток формули зі звіту практики). Для користувача з
n оцінками:

    α_u = α · κ_α / (n + κ_α)        — контентний профіль поступово замінюється CF
    β_u = β · n / (n + κ)            — довіра до CF зростає з історією оцінок
    δ_u = δ · κ_q / (n + κ_q)        — вплив пріору згасає з появою даних
    γ_c = γ · [контекст задано]      — контекст отримує фіксовану частку впливу
    (α', β', δ') = (1 − γ_c) · (α_u, β_u, δ_u) / (α_u + β_u + δ_u),   γ' = γ_c

Граничні випадки: при n = 0 вага CF дорівнює нулю й модель спирається на
пріор і контент; при n → ∞ (без контексту) ранжування збігається з iALS.
Параметри (α, δ, κ, κ_q, κ_α) калібровано на валідаційних даних
(pipeline/evaluate.py, експеримент E9).

Усі складові нормалізуються в (0,1) стандартизацією з логістичним
стисненням, тому ваги мають однаковий «масштаб впливу».

Після ранжування застосовується Maximal Marginal Relevance
(Carbonell & Goldstein, 1998) для боротьби з надмірною спеціалізацією:

    MMR = argmax_i [ λ·r̂_i − (1 − λ)·max_{j∈S} sim(i, j) ]
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class HybridConfig:
    alpha: float = 0.10        # контент (початкова вага)
    beta: float = 1.00         # колаборативна складова (асимптотична вага)
    gamma: float = 0.25        # частка емоційного контексту
    delta: float = 1.00        # пріор якості/популярності (початкова вага)
    kappa: float = 10.0        # «піврозпад» довіри до CF (к-сть оцінок)
    kappa_prior: float = 1.0   # швидкість згасання пріору
    kappa_alpha: float | None = 3.0  # швидкість згасання контенту; None — вага стала
    kappa_content: float = 8.0
    mmr_lambda: float = 0.95   # найбільша різноманітність за втрати NDCG ≤ 5 % на валідації (E4)


WEIGHT_KEYS = ("alpha", "beta", "gamma", "delta")


def adaptive_weights(cfg: HybridConfig, n_ratings: int, has_cf: bool, has_context: bool,
                     adaptive: bool = True) -> dict[str, float]:
    """Нормовані ваги складових для користувача з ``n_ratings`` оцінками.

    ``adaptive=False`` — базовий варіант зі звіту: фіксовані ваги з
    перерозподілом лише за відсутності CF-сигналу.
    """
    n = n_ratings
    alpha, beta, delta = cfg.alpha, cfg.beta if has_cf else 0.0, cfg.delta
    if adaptive:
        # без CF-сигналу контент лишається єдиним персональним джерелом, тому не згасає
        if has_cf and cfg.kappa_alpha is not None:
            alpha *= cfg.kappa_alpha / (n + cfg.kappa_alpha)
        beta *= n / (n + cfg.kappa) if n else 0.0
        delta *= cfg.kappa_prior / (n + cfg.kappa_prior)
    gamma = cfg.gamma if has_context else 0.0
    total = alpha + beta + delta
    if total == 0:
        return {k: 0.0 for k in WEIGHT_KEYS}
    scale = (1 - gamma) / total
    return {"alpha": alpha * scale, "beta": beta * scale, "gamma": gamma, "delta": delta * scale}


# ---------------------------------------------------------------- content

def standardize(x: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Нормалізація сирих оцінок складової в (0,1): σ((x − mean) / std / T).

    Стандартизація по каталогу робить шкали різних складових порівнянними,
    а логістичне стиснення зберігає порядок серед найкращих кандидатів
    (на відміну від min-max, чутливого до викидів)."""
    sd = x.std()
    if sd < 1e-12:
        return np.full_like(x, 0.5, dtype=float)
    return 1.0 / (1.0 + np.exp(-(x - x.mean()) / (sd * temperature)))


def profile_vector(item_vecs: np.ndarray, idx: np.ndarray, weights: np.ndarray) -> np.ndarray | None:
    """Вектор смаку: зважена сума ембедингів оцінених фільмів.

    Ваги — центровані оцінки (r_uj − r̄_u), тож фільми, оцінені нижче
    за власне середнє, «відштовхують» профіль.
    """
    if len(idx) == 0 or np.allclose(weights, 0):
        return None
    v = weights @ item_vecs[idx]
    n = np.linalg.norm(v)
    return v / n if n > 0 else None


def genre_affinity(genre_matrix: np.ndarray, idx: np.ndarray, centered: np.ndarray,
                   explicit: np.ndarray | None = None, shrink: float = 3.0) -> np.ndarray:
    """Схильність користувача до кожного жанру a_g ∈ [0,1].

    a_g = ½ + ½·tanh( Σ_{j∈R_u, g∈G_j}(r_uj − r̄_u) / (n_g + m) + w_g )
    де m — згладжування для рідкісних жанрів, w_g — явна вага з профілю.
    """
    n_genres = genre_matrix.shape[1]
    s = np.zeros(n_genres)
    if len(idx):
        G = genre_matrix[idx]
        s = (centered @ G) / (G.sum(axis=0) + shrink)
    if explicit is not None:
        s = s + explicit
    return 0.5 + 0.5 * np.tanh(s)


def genre_scores(genre_matrix: np.ndarray, affinity: np.ndarray) -> np.ndarray:
    counts = genre_matrix.sum(axis=1)
    counts[counts == 0] = 1
    return (genre_matrix @ affinity) / counts


def content_scores(item_vecs: np.ndarray, profile: np.ndarray | None, g_scores: np.ndarray,
                   n_signals: int, kappa: float) -> tuple[np.ndarray, np.ndarray | None]:
    """C(u,i) = ω·sim(p_u, x_i) + (1 − ω)·G(u,i),   ω = n/(n + κ_c)."""
    if profile is None:
        return g_scores, None
    sim = item_vecs @ profile
    omega = n_signals / (n_signals + kappa)
    return omega * standardize(sim) + (1 - omega) * g_scores, sim


def bayesian_quality(mean: np.ndarray, count: np.ndarray, prior_weight: float = 10.0) -> np.ndarray:
    """Пріор якості Q(i) ∈ [0,1]: середнє геометричне байєсівської середньої оцінки
    (IMDb weighted rating, масштабованої в [0,1]) та перцентиля популярності —
    фільм має бути і добре оціненим, і достатньо відомим."""
    gm = np.average(mean, weights=np.maximum(count, 1))
    br = (count * mean + prior_weight * gm) / (count + prior_weight)
    lo, hi = br.min(), br.max()
    rating = (br - lo) / (hi - lo) if hi > lo else np.full_like(br, 0.5)
    pop = np.argsort(np.argsort(count)) / max(len(count) - 1, 1)
    return np.sqrt(rating * pop)


def combine(weights: dict[str, float], C: np.ndarray, CF: np.ndarray | None, E: np.ndarray | None,
            Q: np.ndarray) -> np.ndarray:
    s = weights["alpha"] * C + weights["delta"] * Q
    if CF is not None and weights["beta"] > 0:
        s = s + weights["beta"] * CF
    if E is not None and weights["gamma"] > 0:
        s = s + weights["gamma"] * E
    return s


# ---------------------------------------------------------------- diversity

def mmr_rerank(candidates: np.ndarray, scores: np.ndarray, item_vecs: np.ndarray, k: int,
               lam: float, pool_factor: int = 6) -> list[int]:
    """Повертає k індексів з ``candidates`` (відсортованих за спаданням score)."""
    pool = candidates[: max(k * pool_factor, k)]
    if lam >= 1.0 or len(pool) <= 1:
        return list(pool[:k])
    V = item_vecs[pool]
    S = V @ V.T
    rel = scores[pool]
    selected: list[int] = []
    max_sim = np.full(len(pool), -np.inf)
    chosen = np.zeros(len(pool), dtype=bool)
    for _ in range(min(k, len(pool))):
        penalty = np.where(np.isfinite(max_sim), max_sim, 0.0)
        mmr = lam * rel - (1 - lam) * penalty
        mmr[chosen] = -np.inf
        j = int(np.argmax(mmr))
        chosen[j] = True
        selected.append(int(pool[j]))
        max_sim = np.maximum(max_sim, S[j])
    return selected


# ---------------------------------------------------------------- Premium: «Відкриття» та «Разом»

def discovery_adjust(score: np.ndarray, count: np.ndarray, quantile: float = 0.75,
                     penalty: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Режим «Відкриття» — протидія упередженню популярності.

    Повертає (score′, popular): popular — найпопулярніша частина каталогу (кількість оцінок
    вища за квантиль ``quantile`` серед оцінених фільмів), яку слід виключити;
    score′ = score − penalty · σ(score) · z(log(1 + count)) — штраф решті за популярність."""
    rated = count[count > 0]
    threshold = np.quantile(rated, quantile) if len(rated) else np.inf
    pop = np.log1p(count)
    pop_z = (pop - pop.mean()) / (pop.std() or 1.0)
    return score - penalty * score.std() * pop_z, count > threshold


def zscore(x: np.ndarray) -> np.ndarray:
    return (x - x.mean()) / (x.std() or 1.0)


def group_aggregate(Z: np.ndarray, misery_weight: float = 0.5) -> np.ndarray:
    """Агрегація для групи (рядки Z — z-оцінки каталогу для кожного учасника).

    (1 − w)·mean + w·min: w = 0 — середнє (average), w = 1 — «найменш задоволений»
    (least misery), проміжні значення — «середнє без нещасних»."""
    return (1 - misery_weight) * Z.mean(0) + misery_weight * Z.min(0)

"""Гібридна модель: адаптивні ваги, нормалізація, контент, MMR."""
import numpy as np
import pytest

from app.ml.hybrid import (HybridConfig, adaptive_weights, bayesian_quality, combine, content_scores,
                           genre_affinity, mmr_rerank, profile_vector, standardize)

CFG = HybridConfig()


@pytest.mark.parametrize("n", [0, 1, 3, 10, 100, 1000])
@pytest.mark.parametrize("ctx", [True, False])
def test_weights_sum_to_one(n, ctx):
    w = adaptive_weights(CFG, n, has_cf=True, has_context=ctx)
    assert sum(w.values()) == pytest.approx(1.0)
    assert all(v >= 0 for v in w.values())


def test_cold_user_relies_on_quality_prior():
    w = adaptive_weights(CFG, 0, has_cf=True, has_context=False)
    assert w["beta"] == 0.0
    assert w["delta"] > w["alpha"]


def test_cf_weight_grows_and_prior_decays_with_history():
    ws = [adaptive_weights(CFG, n, has_cf=True, has_context=False) for n in (0, 1, 5, 20, 100)]
    betas = [w["beta"] for w in ws]
    deltas = [w["delta"] for w in ws]
    assert betas == sorted(betas)
    assert deltas == sorted(deltas, reverse=True)
    assert ws[-1]["beta"] > 0.8


def test_context_weight_is_fixed_share():
    w = adaptive_weights(CFG, 10, has_cf=True, has_context=True)
    assert w["gamma"] == pytest.approx(CFG.gamma)


def test_no_cf_signal_redistributes_without_division_error():
    """TEST-05: відсутність CF-сигналу не призводить до ділення на нуль."""
    w = adaptive_weights(CFG, 50, has_cf=False, has_context=False)
    assert w["beta"] == 0.0
    assert sum(w.values()) == pytest.approx(1.0)
    zero = adaptive_weights(HybridConfig(alpha=0, beta=0, delta=0), 5, has_cf=False, has_context=False)
    assert all(v == 0 for v in zero.values())


def test_non_adaptive_mode_keeps_fixed_ratio():
    cfg = HybridConfig(alpha=0.45, beta=0.35, gamma=0.2, delta=0.0)
    w1 = adaptive_weights(cfg, 1, True, True, adaptive=False)
    w2 = adaptive_weights(cfg, 500, True, True, adaptive=False)
    assert w1 == pytest.approx(w2)
    assert w1["alpha"] / w1["beta"] == pytest.approx(0.45 / 0.35)


def test_standardize_preserves_order_and_range():
    x = np.array([3.0, -1.0, 10.0, 0.5, 2.0])
    s = standardize(x)
    assert np.all((s > 0) & (s < 1))
    assert list(np.argsort(s)) == list(np.argsort(x))
    assert np.allclose(standardize(np.ones(5)), 0.5)


def test_profile_vector_points_towards_liked_items():
    X = np.eye(3)
    p = profile_vector(X, np.array([0, 1]), np.array([1.0, -1.0]))
    assert p[0] > 0 > p[1]
    assert np.linalg.norm(p) == pytest.approx(1.0)
    assert profile_vector(X, np.array([], dtype=int), np.array([])) is None


def test_genre_affinity_reflects_centered_ratings():
    G = np.array([[1, 0], [1, 0], [0, 1]], dtype=float)
    a = genre_affinity(G, np.array([0, 1, 2]), np.array([1.0, 1.0, -1.0]))
    assert a[0] > 0.5 > a[1]


def test_content_scores_fallback_to_genres_without_profile():
    g = np.array([0.2, 0.8])
    c, sim = content_scores(np.eye(2), None, g, n_signals=0, kappa=8)
    assert sim is None and np.array_equal(c, g)


def test_bayesian_quality_penalizes_few_votes():
    mean = np.array([5.0, 4.2, 3.0])
    count = np.array([1, 300, 300])
    q = bayesian_quality(mean, count)
    assert q[1] > q[0]          # 300 оцінок 4.2 > одна п'ятірка
    assert q[1] > q[2]
    assert np.all((q >= 0) & (q <= 1))


def test_combine_is_weighted_sum():
    w = {"alpha": 0.2, "beta": 0.5, "gamma": 0.1, "delta": 0.2}
    C, CF, E, Q = (np.full(3, v) for v in (1.0, 2.0, 3.0, 4.0))
    assert np.allclose(combine(w, C, CF, E, Q), 0.2 + 1.0 + 0.3 + 0.8)
    assert np.allclose(combine(w, C, None, None, Q), 0.2 + 0.8)


def test_mmr_without_diversity_keeps_relevance_order():
    rng = np.random.default_rng(0)
    V = rng.normal(size=(30, 8))
    scores = rng.random(30)
    cand = np.argsort(-scores)
    assert mmr_rerank(cand, scores, V, 10, lam=1.0) == list(cand[:10])


def test_mmr_increases_diversity():
    V = np.array([[1, 0], [0.99, 0.01], [0.98, 0.02], [0, 1]], dtype=float)
    V /= np.linalg.norm(V, axis=1, keepdims=True)
    scores = np.array([1.0, 0.99, 0.98, 0.7])
    cand = np.argsort(-scores)
    picked = mmr_rerank(cand, scores, V, 2, lam=0.5)
    assert picked[0] == 0 and picked[1] == 3


def test_content_weight_decays_only_with_cf_signal():
    near = adaptive_weights(CFG, 1, has_cf=True, has_context=False)
    far = adaptive_weights(CFG, 200, has_cf=True, has_context=False)
    assert near["alpha"] > 10 * far["alpha"]
    alone = adaptive_weights(CFG, 200, has_cf=False, has_context=False)
    assert alone["alpha"] > 0.9          # без CF контент лишається основним персональним джерелом


def test_limit_behaviour_matches_ials():
    """При n → ∞ без контексту гібрид збігається з чистою CF-складовою."""
    assert adaptive_weights(CFG, 10**6, has_cf=True, has_context=False)["beta"] == pytest.approx(1.0, abs=1e-4)

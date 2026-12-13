"""Матрична факторизація (явна та неявна), емоції, моделювання користувача."""
import numpy as np
import pytest

from app.ml.emotions import CONTEXT_BY_CODE, N_EMOTIONS, context_match, genre_prior
from app.ml.mf import BiasedMF, IALSConfig, ImplicitALS, MFConfig
from app.ml.user_model import intent_distribution, kmeans, normalized_entropy, pca, time_slot


def _synthetic(n_users=60, n_items=40, k=3, density=0.4, seed=0):
    """Оцінки, згенеровані з істинної низькорангової моделі."""
    rng = np.random.default_rng(seed)
    P, Q = rng.normal(size=(n_users, k)), rng.normal(size=(n_items, k))
    full = np.clip(3.5 + (P @ Q.T) * 0.6, 0.5, 5)
    mask = rng.random((n_users, n_items)) < density
    u, i = np.nonzero(mask)
    return u, i, full[u, i], full, mask


def test_biased_mf_fits_low_rank_data():
    u, i, r, full, mask = _synthetic()
    mf = BiasedMF(MFConfig(factors=3, reg=0.05, iterations=15)).fit(u, i, r, *full.shape)
    assert mf.train_rmse[-1] < mf.train_rmse[0]
    tu, ti = np.nonzero(~mask)
    test_rmse = np.sqrt(np.mean((mf.predict(tu, ti) - full[tu, ti]) ** 2))
    baseline = np.sqrt(np.mean((r.mean() - full[tu, ti]) ** 2))
    assert test_rmse < baseline


def test_mf_fold_in_matches_trained_user():
    u, i, r, full, _ = _synthetic()
    mf = BiasedMF(MFConfig(factors=3, iterations=10)).fit(u, i, r, *full.shape)
    sel = u == 0
    p, b = mf.fold_in(i[sel], r[sel])
    pred = mf.predict_user(p, b)
    assert np.corrcoef(pred, full[0])[0, 1] > 0.5


def test_ials_ranks_observed_items_higher():
    u, i, r, full, mask = _synthetic(density=0.3)
    model = ImplicitALS(IALSConfig(factors=8, reg=1.0, iterations=8)).fit(u, i, r, *full.shape)
    x = model.fold_in(i[u == 0], r[u == 0])
    s = model.scores(x)
    assert s[mask[0]].mean() > s[~mask[0]].mean()
    assert np.allclose(model.fold_in(np.array([], dtype=int), np.array([])), 0)


def test_genre_prior_and_context_match():
    assert genre_prior([]).shape == (N_EMOTIONS,)
    comedy, horror = genre_prior([35]), genre_prior([27])
    uplifting, thrill = CONTEXT_BY_CODE["uplifting"], CONTEXT_BY_CODE["thrill"]
    assert context_match(comedy, uplifting) > context_match(horror, uplifting)
    assert context_match(horror, thrill) > context_match(comedy, thrill)
    batch = context_match(np.vstack([comedy, horror]), uplifting)
    assert batch.shape == (2,) and np.all((batch >= 0) & (batch <= 1))


def test_entropy_bounds():
    assert normalized_entropy(np.array([5, 0, 0])) == pytest.approx(0.0)
    assert normalized_entropy(np.array([3, 3, 3])) == pytest.approx(1.0)


def test_kmeans_separates_clusters():
    rng = np.random.default_rng(1)
    X = np.vstack([rng.normal(0, 0.1, (30, 2)), rng.normal(5, 0.1, (30, 2))])
    centers, labels = kmeans(X, 2, n_init=3)  # повертає (центри, мітки)
    assert len(set(labels[:30])) == 1 and len(set(labels[30:])) == 1
    assert labels[0] != labels[-1]


def test_pca_shapes():
    X = np.random.default_rng(0).normal(size=(50, 6))
    out = pca(X, 2)
    assert out[0].shape == (50, 2)


def test_intent_distribution_prefers_slot_history():
    ctx = ["relax", "thrill"]
    hist = [("thrill", 22, 5)] * 5 + [("relax", 20, 1)] * 5   # трилери — у вихідні вночі
    slot = time_slot(22, 5)
    dist = intent_distribution(hist, slot, ctx)
    assert sum(dist.values()) == pytest.approx(1.0)
    assert dist["thrill"] > dist["relax"]
    assert intent_distribution(hist, time_slot(20, 1), ctx)["relax"] > 0.5

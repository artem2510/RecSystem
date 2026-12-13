"""Метрики якості ранжування та прогнозу."""
import math

import numpy as np
import pytest

from app.ml.metrics import (average_precision, bootstrap_ci, hit_rate, holm, intra_list_diversity, mae, ndcg_at_k,
                            novelty, precision_at_k, recall_at_k, rmse, roc_auc)

RANKED = [5, 1, 7, 3, 9]
RELEVANT = {1, 3, 4}


def test_precision_recall():
    assert precision_at_k(RANKED, RELEVANT, 5) == pytest.approx(2 / 5)
    assert recall_at_k(RANKED, RELEVANT, 5) == pytest.approx(2 / 3)
    assert precision_at_k(RANKED, RELEVANT, 1) == 0.0


def test_ndcg_perfect_and_manual():
    gains = {1: 2.0, 3: 1.0}
    assert ndcg_at_k([1, 3, 5], gains, 3) == pytest.approx(1.0)
    # експоненційний виграш 2^g − 1 (Burges et al., 2005)
    dcg = 3.0 / math.log2(3) + 1.0 / math.log2(5)
    idcg = 3.0 / math.log2(2) + 1.0 / math.log2(3)
    assert ndcg_at_k(RANKED, gains, 5) == pytest.approx(dcg / idcg)
    assert ndcg_at_k(RANKED, {}, 5) == 0.0


def test_map_and_hit_rate():
    assert average_precision([1, 2, 3], {1, 3}, 3) == pytest.approx((1 + 2 / 3) / 2)
    assert hit_rate(RANKED, RELEVANT, 2) == 1.0
    assert hit_rate(RANKED, {42}, 5) == 0.0


def test_diversity_and_novelty():
    V = np.eye(3)
    assert intra_list_diversity([0, 1, 2], V) == pytest.approx(1.0)
    assert intra_list_diversity([0, 0], V) == pytest.approx(0.0)
    pop = np.array([0.5, 0.01])
    assert novelty([1], pop) > novelty([0], pop)


def test_error_metrics():
    p, t = np.array([3.0, 4.0]), np.array([4.0, 4.0])
    assert rmse(p, t) == pytest.approx(math.sqrt(0.5))
    assert mae(p, t) == pytest.approx(0.5)


def test_roc_auc():
    labels = np.array([0, 0, 1, 1])
    assert roc_auc(np.array([0.1, 0.2, 0.8, 0.9]), labels) == pytest.approx(1.0)
    assert roc_auc(np.array([0.9, 0.8, 0.2, 0.1]), labels) == pytest.approx(0.0)
    assert roc_auc(np.array([0.5, 0.5, 0.5, 0.5]), labels) == pytest.approx(0.5)


def test_holm_correction_is_monotone_and_capped():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.9})
    assert adj["a"] == pytest.approx(0.04)
    assert adj["c"] == pytest.approx(0.09)
    assert adj["b"] == pytest.approx(0.09)   # не менше за попереднє скориговане
    assert adj["d"] == pytest.approx(0.9)


def test_bootstrap_ci_covers_mean():
    lo, hi = bootstrap_ci(np.random.default_rng(1).normal(0.5, 1, 400))
    assert 0.3 < lo < 0.5 < hi < 0.7

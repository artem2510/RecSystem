"""Sentence-BERT без завантаження справжньої моделі: підставні (stub/mock) токенізатор і трансформер."""
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from app.ml.context_classifier import ContextClassifier
from app.ml.sbert import SbertEncoder
from app.services.engine import RecommendationEngine


class KeywordEncoder:
    """Stub енкодера: вектор — нормовані ознаки наявності ключових слів."""
    WORDS = ("весел", "спокій", "адреналін", "надих", "романт", "сумн", "магі", "подум")

    def encode(self, texts):
        E = np.array([[1.0 if w in t.lower() else 0.05 for w in self.WORDS] for t in texts])
        return E / np.linalg.norm(E, axis=1, keepdims=True)


def test_load_returns_none_without_model(tmp_path):
    assert SbertEncoder.load(tmp_path / "missing") is None


def test_load_returns_none_when_torch_is_unavailable(tmp_path):
    with patch.dict(sys.modules, {"torch": None}):  # import torch → ImportError
        assert SbertEncoder.load(tmp_path) is None


def test_encode_uses_masked_mean_pooling():
    torch = pytest.importorskip("torch")
    hidden = torch.tensor([[[3.0, 0.0], [0.0, 4.0], [99.0, 99.0]]])  # третій токен — заповнювач
    tokenizer = MagicMock(return_value={"input_ids": torch.ones(1, 3), "attention_mask": torch.tensor([[1, 1, 0]])})
    model = MagicMock(return_value=SimpleNamespace(last_hidden_state=hidden))
    vec = SbertEncoder(tokenizer, model, torch).encode(["текст"])
    assert np.allclose(vec, [[0.6, 0.8]])  # середнє (1.5, 2) після L2-нормалізації
    tokenizer.assert_called_once()


def test_encode_splits_into_batches():
    torch = pytest.importorskip("torch")

    def tokenizer(texts, **_):
        return {"attention_mask": torch.ones(len(texts), 2)}

    def model(attention_mask):
        return SimpleNamespace(last_hidden_state=torch.ones(len(attention_mask), 2, 4))
    assert SbertEncoder(tokenizer, model, torch).encode(["a"] * 5, batch_size=2).shape == (5, 4)


def test_classifier_combines_tfidf_with_encoder():
    clf = ContextClassifier(encoder=KeywordEncoder()).fit()
    p = clf.predict_proba(["магія", "сумно"])
    assert np.allclose(p.sum(1), 1)
    assert clf.predict("магія навколо")["context"] == "escape"


def test_engine_semantic_search_with_stub_encoder():
    engine = RecommendationEngine()
    assert engine.semantic_search("будь-що") == []  # енкодер ще не завантажено
    engine.state = SimpleNamespace(X=np.eye(3), movie_ids=np.array([10, 20, 30]))
    engine.encoder = MagicMock()
    engine.encoder.encode.return_value = np.array([[0.1, 0.9, 0.3]])
    assert [m for m, _ in engine.semantic_search("запит")] == [20, 30]


def test_engine_enables_sbert_when_loaded(monkeypatch):
    engine = RecommendationEngine()
    monkeypatch.setattr("app.services.engine.SbertEncoder.load", lambda _: None)
    engine._load_sbert()
    assert engine.encoder is None
    stub = KeywordEncoder()
    monkeypatch.setattr("app.services.engine.SbertEncoder.load", lambda _: stub)
    engine._load_sbert()
    assert engine.encoder is stub and engine.classifier.encoder is stub


def test_failed_retrain_keeps_previous_model(monkeypatch):
    engine = RecommendationEngine()
    engine.state = before = object()
    monkeypatch.setattr("app.services.engine.SessionLocal", MagicMock())
    monkeypatch.setattr("app.services.engine.build_state", MagicMock(side_effect=RuntimeError("зіпсовані дані")))
    engine.retrain()
    assert engine.state is before and not engine._retrain_lock.locked()

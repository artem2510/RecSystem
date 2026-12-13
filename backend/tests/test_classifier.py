"""Класифікатор емоційного контексту з тексту (без SBERT — лише TF-IDF + softmax)."""
import pytest

from app.ml.context_classifier import ContextClassifier, detect_genres
from app.ml.text import SoftmaxRegression, TfidfVectorizer, stratified_kfold


@pytest.fixture(scope="module")
def clf():
    return ContextClassifier(encoder=None).fit()


def test_prediction_is_distribution(clf):
    out = clf.predict("хочу щось легке")
    assert out["context"] in out["distribution"]
    assert sum(out["distribution"].values()) == pytest.approx(1.0, abs=1e-3)
    assert 0 < out["confidence"] <= 1


@pytest.mark.parametrize("text,expected", [
    ("романтичний вечір удвох", "romance"),
    ("хочу поплакати", "catharsis"),
])
def test_obvious_phrases(clf, text, expected):
    assert clf.predict(text)["context"] == expected


def test_genre_mentions_are_detected():
    assert 27 in detect_genres("хочу жахи на ніч")
    assert 35 in detect_genres("якусь комедію")
    assert detect_genres("просто щось подивитись") == []


def test_tfidf_and_softmax_learn_separable_data():
    docs = ["кіт мурчить", "кіт спить", "пес гавкає", "пес бігає"] * 3
    y = ["cat", "cat", "dog", "dog"] * 3
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
    X = vec.fit_transform(docs)
    model = SoftmaxRegression(l2=0.1).fit(X, y)
    assert list(model.predict(vec.transform(["кіт", "пес"]))) == ["cat", "dog"]


def test_stratified_kfold_covers_all_samples():
    y = ["a"] * 10 + ["b"] * 10
    seen = []
    for train, test in stratified_kfold(y, k=5):
        assert not set(train) & set(test)
        seen.extend(test)
    assert sorted(seen) == list(range(20))

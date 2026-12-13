"""Класичні NLP-моделі, реалізовані на NumPy/SciPy.

* ``TfidfVectorizer`` — зважування TF-IDF (Salton & Buckley, 1988) зі
  згладженим IDF та L2-нормалізацією; підтримує словесні та символьні
  n-грами (символьні стійкі до морфології української мови).
* ``SoftmaxRegression`` — мультиноміальна логістична регресія з
  L2-регуляризацією, оптимізація L-BFGS.
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np
from scipy import sparse
from scipy.optimize import minimize
from scipy.special import logsumexp

_WORD_RE = re.compile(r"[a-zа-щьюяґєії0-9']+", re.IGNORECASE)

STOP_WORDS = frozenset(
    """a an the and or of to in on at for with by from as is are was were be been his her their its
    he she they it this that these those who whom which what when where while into about after
    before over under than then so but not no only also has have had will would can could
    і й та а але або в у на з із зі до по за від для про що як це він вона вони його її їх
    який яка яке які коли де щоб же чи не ні так вже ще бути був була було були мене мені
    мій моя хочу хочеться щось якийсь фільм фільми кіно подивитися""".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall(text.lower()) if t not in STOP_WORDS and len(t) > 1]


class TfidfVectorizer:
    def __init__(self, analyzer: str = "word", ngram_range: tuple[int, int] = (1, 1),
                 min_df: int = 1, max_features: int | None = None, sublinear_tf: bool = True):
        self.analyzer = analyzer
        self.ngram_range = ngram_range
        self.min_df = min_df
        self.max_features = max_features
        self.sublinear_tf = sublinear_tf
        self.vocabulary_: dict[str, int] = {}
        self.idf_: np.ndarray | None = None

    def _features(self, doc: str) -> list[str]:
        lo, hi = self.ngram_range
        if self.analyzer == "char_wb":
            feats = []
            for word in tokenize(doc):
                w = f" {word} "
                for n in range(lo, hi + 1):
                    feats.extend(w[i:i + n] for i in range(max(1, len(w) - n + 1)))
            return feats
        toks = tokenize(doc)
        feats = []
        for n in range(lo, hi + 1):
            feats.extend(" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1))
        return feats

    def fit(self, docs: list[str]) -> "TfidfVectorizer":
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(self._features(d)))
        terms = [t for t, c in df.items() if c >= self.min_df]
        terms.sort(key=lambda t: (-df[t], t))
        if self.max_features:
            terms = terms[: self.max_features]
        self.vocabulary_ = {t: i for i, t in enumerate(sorted(terms))}
        n = len(docs)
        dfv = np.array([df[t] for t in sorted(terms)], dtype=float)
        self.idf_ = np.log((1 + n) / (1 + dfv)) + 1.0
        return self

    def transform(self, docs: list[str]) -> sparse.csr_matrix:
        rows, cols, vals = [], [], []
        for r, d in enumerate(docs):
            counts = Counter(f for f in self._features(d) if f in self.vocabulary_)
            for term, c in counts.items():
                rows.append(r)
                cols.append(self.vocabulary_[term])
                vals.append(1 + np.log(c) if self.sublinear_tf else c)
        X = sparse.csr_matrix((vals, (rows, cols)), shape=(len(docs), len(self.vocabulary_)))
        X = X @ sparse.diags(self.idf_)
        norms = np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel())
        norms[norms == 0] = 1.0
        return sparse.diags(1.0 / norms) @ X

    def fit_transform(self, docs: list[str]) -> sparse.csr_matrix:
        return self.fit(docs).transform(docs)


class SoftmaxRegression:
    """Мультиноміальна логістична регресія: P(y=k|x) = softmax(xW + b)_k."""

    def __init__(self, l2: float = 1.0, max_iter: int = 300):
        self.l2 = l2
        self.max_iter = max_iter
        self.classes_: np.ndarray | None = None
        self.W: np.ndarray | None = None
        self.b: np.ndarray | None = None

    def fit(self, X, y) -> "SoftmaxRegression":
        y = np.asarray(y)
        self.classes_ = np.unique(y)
        idx = np.searchsorted(self.classes_, y)
        n, d = X.shape
        k = len(self.classes_)
        Y = np.zeros((n, k))
        Y[np.arange(n), idx] = 1.0

        def objective(theta):
            W = theta[: d * k].reshape(d, k)
            b = theta[d * k:]
            Z = X @ W + b
            logp = Z - logsumexp(Z, axis=1, keepdims=True)
            loss = -(Y * logp).sum() / n + 0.5 * self.l2 * (W * W).sum() / n
            G = (np.exp(logp) - Y) / n
            gW = X.T @ G + self.l2 * W / n
            gb = G.sum(axis=0)
            return loss, np.concatenate([np.asarray(gW).ravel(), gb])

        res = minimize(objective, np.zeros(d * k + k), jac=True, method="L-BFGS-B",
                       options={"maxiter": self.max_iter})
        self.W = res.x[: d * k].reshape(d, k)
        self.b = res.x[d * k:]
        return self

    def predict_proba(self, X) -> np.ndarray:
        Z = np.asarray(X @ self.W) + self.b
        return np.exp(Z - logsumexp(Z, axis=1, keepdims=True))

    def predict(self, X) -> np.ndarray:
        return self.classes_[np.argmax(self.predict_proba(X), axis=1)]


def stratified_kfold(y, k: int = 5, seed: int = 42):
    """Генератор (train_idx, test_idx) зі збереженням пропорцій класів."""
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    folds = [[] for _ in range(k)]
    for cls in np.unique(y):
        idx = np.flatnonzero(y == cls)
        rng.shuffle(idx)
        for j, i in enumerate(idx):
            folds[j % k].append(i)
    for j in range(k):
        test = np.array(sorted(folds[j]))
        train = np.array(sorted(i for f in range(k) if f != j for i in folds[f]))
        yield train, test

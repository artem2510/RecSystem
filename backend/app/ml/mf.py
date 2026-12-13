"""Колаборативна фільтрація: зміщена матрична факторизація (Koren et al., 2009).

Модель прогнозу:   r̂_ui = μ + b_u + b_i + p_uᵀ q_i

Навчання методом чергування найменших квадратів (ALS) з регуляризацією,
зваженою кількістю оцінок (ALS-WR, Zhou et al., 2008). На кожному кроці
при фіксованих факторах предметів для кожного користувача розв'язується
задача гребеневої регресії відносно розширеного вектора [p_u, b_u]
(і симетрично для предметів). Зміщення включено в систему рівнянь як
додаткова координата з константною ознакою 1.

``fold_in`` дозволяє отримати фактори нового користувача за кілька
мілісекунд без перенавчання всієї моделі — ключ до миттєвої
персоналізації після онбордингу.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import sparse


@dataclass
class MFConfig:
    factors: int = 24
    reg: float = 0.08
    bias_reg: float = 2.0
    iterations: int = 12
    seed: int = 7


class BiasedMF:
    def __init__(self, config: MFConfig | None = None):
        self.cfg = config or MFConfig()
        self.mu = 0.0
        self.P: np.ndarray | None = None
        self.Q: np.ndarray | None = None
        self.bu: np.ndarray | None = None
        self.bi: np.ndarray | None = None
        self.train_rmse: list[float] = []

    def fit(self, users: np.ndarray, items: np.ndarray, ratings: np.ndarray,
            n_users: int, n_items: int) -> "BiasedMF":
        cfg = self.cfg
        rng = np.random.default_rng(cfg.seed)
        self.mu = float(ratings.mean())
        R = sparse.csr_matrix((ratings - self.mu, (users, items)), shape=(n_users, n_items))
        Rt = R.T.tocsr()
        k = cfg.factors
        self.P = rng.normal(0, 0.1, (n_users, k))
        self.Q = rng.normal(0, 0.1, (n_items, k))
        self.bu = np.zeros(n_users)
        self.bi = np.zeros(n_items)
        self.train_rmse = []
        for _ in range(cfg.iterations):
            self.P, self.bu = self._solve_side(R, self.Q, self.bi)
            self.Q, self.bi = self._solve_side(Rt, self.P, self.bu)
            pred = self.predict(users, items)
            self.train_rmse.append(float(np.sqrt(np.mean((pred - ratings) ** 2))))
        return self

    def _solve_side(self, R: sparse.csr_matrix, F: np.ndarray, other_bias: np.ndarray):
        n, k = R.shape[0], F.shape[1]
        X = np.zeros((n, k))
        b = np.zeros(n)
        for u in range(n):
            lo, hi = R.indptr[u], R.indptr[u + 1]
            if lo == hi:
                continue
            idx = R.indices[lo:hi]
            target = R.data[lo:hi] - other_bias[idx]
            X[u], b[u] = self._ridge(F[idx], target)
        return X, b

    def _ridge(self, F: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, float]:
        """Розв'язок min ‖[F 1]·[x; b] − y‖² + λ·n·‖x‖² + λ_b·b²."""
        n, k = F.shape
        A = np.hstack([F, np.ones((n, 1))])
        reg = np.full(k + 1, self.cfg.reg * n)
        reg[-1] = self.cfg.bias_reg
        sol = np.linalg.solve(A.T @ A + np.diag(reg), A.T @ target)
        return sol[:k], float(sol[k])

    def fold_in(self, items: np.ndarray, ratings: np.ndarray) -> tuple[np.ndarray, float]:
        """Фактори (p_u, b_u) для користувача, якого не було під час навчання."""
        if len(items) == 0:
            return np.zeros(self.cfg.factors), 0.0
        target = ratings - self.mu - self.bi[items]
        return self._ridge(self.Q[items], target)

    def predict(self, users: np.ndarray, items: np.ndarray) -> np.ndarray:
        return self.mu + self.bu[users] + self.bi[items] + np.einsum("ij,ij->i", self.P[users], self.Q[items])

    def predict_user(self, p_u: np.ndarray, b_u: float) -> np.ndarray:
        """Прогноз оцінок одного користувача для всіх предметів."""
        return np.clip(self.mu + b_u + self.bi + self.Q @ p_u, 0.5, 5.0)


@dataclass
class IALSConfig:
    factors: int = 64
    reg: float = 40.0
    alpha: float = 1.5
    iterations: int = 12
    seed: int = 11


class ImplicitALS:
    """Колаборативна фільтрація для неявного зворотного зв'язку (Hu, Koren, Volinsky, 2008).

    Факт взаємодії p_ui = 1, якщо користувач оцінив фільм, інакше 0.
    Довіра до спостереження зростає з оцінкою:  c_ui = 1 + α · r_ui.
    Мінімізується  Σ_{u,i} c_ui (p_ui − x_uᵀ y_i)² + λ (‖X‖² + ‖Y‖²),
    розв'язок для кожного користувача в замкненій формі:

        x_u = (YᵀY + Yᵀ(Cᵘ − I)Y + λI)⁻¹ Yᵀ Cᵘ p(u)

    Прийом з попереднім обчисленням YᵀY дає складність O(k²·n_u + k³)
    на користувача. На відміну від регресії на значення оцінок, модель
    навчається саме ранжуванню — що оцінить/подивиться користувач, —
    тому значно краща в задачі top-N (Cremonesi et al., 2010).
    """

    def __init__(self, config: IALSConfig | None = None):
        self.cfg = config or IALSConfig()
        self.X: np.ndarray | None = None
        self.Y: np.ndarray | None = None

    def _confidence(self, ratings: np.ndarray) -> np.ndarray:
        return self.cfg.alpha * ratings

    def fit(self, users: np.ndarray, items: np.ndarray, ratings: np.ndarray,
            n_users: int, n_items: int) -> "ImplicitALS":
        rng = np.random.default_rng(self.cfg.seed)
        k = self.cfg.factors
        Cu = sparse.csr_matrix((self._confidence(ratings), (users, items)), shape=(n_users, n_items))
        Ci = Cu.T.tocsr()
        self.X = rng.normal(0, 0.01, (n_users, k))
        self.Y = rng.normal(0, 0.01, (n_items, k))
        for _ in range(self.cfg.iterations):
            self.X = self._solve(Cu, self.Y)
            self.Y = self._solve(Ci, self.X)
        return self

    def _solve(self, C: sparse.csr_matrix, F: np.ndarray) -> np.ndarray:
        k = F.shape[1]
        FtF = F.T @ F + self.cfg.reg * np.eye(k)
        out = np.zeros((C.shape[0], k))
        for u in range(C.shape[0]):
            lo, hi = C.indptr[u], C.indptr[u + 1]
            if lo == hi:
                continue
            out[u] = self._solve_row(FtF, F[C.indices[lo:hi]], C.data[lo:hi])
        return out

    @staticmethod
    def _solve_row(FtF: np.ndarray, Fu: np.ndarray, c: np.ndarray) -> np.ndarray:
        A = FtF + (Fu.T * c) @ Fu
        b = Fu.T @ (1.0 + c)
        return np.linalg.solve(A, b)

    def fold_in(self, items: np.ndarray, ratings: np.ndarray) -> np.ndarray:
        if len(items) == 0:
            return np.zeros(self.cfg.factors)
        FtF = self.Y.T @ self.Y + self.cfg.reg * np.eye(self.cfg.factors)
        return self._solve_row(FtF, self.Y[items], self._confidence(ratings))

    def scores(self, x_u: np.ndarray) -> np.ndarray:
        return self.Y @ x_u

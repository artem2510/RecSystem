"""Крок 4 пайплайну: офлайн-експерименти для оцінювання якості системи.

Експерименти (результати → ``data/artifacts/evaluation.json``):

  E1. Порівняння методів ранжування (популярність, CBF-LSA, CBF-SBERT,
      MF явних оцінок, iALS, гібрид з вагами звіту, адаптивний гібрид та його
      абляція, +MMR) за Precision/Recall/NDCG/MAP/HitRate@K, покриттям, ILD та новизною.
  E2. Холодний старт: якість залежно від кількості оцінок нового користувача (0…40).
  E3. Чутливість до параметрів κ (довіра до CF) та δ (пріор).
  E4. Компроміс точність ↔ різноманітність для MMR (λ).
  E5. Точність прогнозу оцінок (RMSE/MAE) і вплив розмірності факторів.
  E6. Валідація емоційної моделі на користувацьких тегах MovieLens (ROC-AUC).
  E7. Крос-валідація класифікатора емоційного контексту.
  E8. Підбір гіперпараметрів iALS (k, λ, α).
  E9. Калібрування адаптивних ваг (α, δ, κ, κ_q, κ_α).
  E10. Вплив емоційного контексту на видачу: частка фільмів з тегами цільових
       емоцій у топ-10 та ціна в NDCG залежно від γ.

Підбір (E3, E4, E8, E9, сітка γ в E10) виконується на валідаційних даних, підсумкові
числа (E1, E2, E5, E10) — на тестових; поділ описано в ``pipeline/bench.py``.
Релевантні — приховані фільми з оцінкою ≥ 4; градуйована релевантність для NDCG —
(r − 3) для r ≥ 3.5; кандидати — усі фільми, не оцінені в навчальній частині.
Значущість — парний критерій Вілкоксона з поправкою Голма.

Запуск:  python -m pipeline.evaluate
"""
from __future__ import annotations

import itertools
import json
import time
from dataclasses import asdict, replace
from datetime import datetime

import numpy as np
from scipy import stats

from app.ml import hybrid, metrics
from app.ml.context_classifier import cross_validate
from app.ml.emotions import CONTEXTS, EMOTION_CODES, EMOTIONS
from app.ml.mf import IALSConfig, MFConfig
from app.ml.sbert import SbertEncoder
from pipeline.bench import (CFG, COLD_NS, KS, METHODS, REPORT_CFG, SEED, ColdStartBench, Data, Scorer,
                            WarmValidation, evaluate_users, fit_mf, graded_gains, split, to_arrays)
from pipeline.paths import ARTIFACTS_DIR, MODEL_DIR

TUNED = ("alpha", "delta", "kappa", "kappa_prior", "kappa_alpha")


def compare(pairs: dict[str, tuple[np.ndarray, np.ndarray]]) -> dict:
    """Парні порівняння (a, b): різниця середніх a − b, 95 % ДІ, Вілкоксон, поправка Голма."""
    pairs = {k: (a, b) for k, (a, b) in pairs.items() if not np.allclose(a, b)}
    raw = {k: float(stats.wilcoxon(a, b).pvalue) for k, (a, b) in pairs.items()}
    adjusted = metrics.holm(raw)
    return {k: {"mean_diff": float((a - b).mean()), "ci95": metrics.bootstrap_ci(a - b), "p_value": raw[k],
                "p_holm": adjusted[k], "significant": adjusted[k] < 0.05} for k, (a, b) in pairs.items()}


# ---------------------------------------------------------------- підбір параметрів (валідаційні дані)

def e8_ials_grid(data, fit, val, sample):
    """Підбір гіперпараметрів iALS (k, λ, α) за NDCG@10."""
    grid = []
    for k, reg, alpha in itertools.product((32, 64), (8, 40, 120), (0.5, 1.5, 4.0)):
        sc = Scorer(data, fit, data.users, IALSConfig(factors=k, reg=reg, alpha=alpha, iterations=10))
        ndcg = evaluate_users(sc, sample, fit, val, "ials")["summary"]["ndcg@10"]
        grid.append({"factors": k, "reg": reg, "alpha": alpha, "ndcg@10": ndcg})
    best = max(grid, key=lambda x: x["ndcg@10"])
    print("  найкраща:", best)
    return {"grid": grid, "best": best}


def e9_calibration(bench: ColdStartBench, warm: WarmValidation) -> dict:
    """Максимізація J = ½·(середній NDCG@10 кривої холодного старту) + ½·(NDCG@10 «теплих»)."""
    def evaluate(cfg: hybrid.HybridConfig) -> dict:
        curve = bench.curve(bench.val, "hybrid", cfg=cfg)
        cold, hot = float(np.mean(curve[1:])), warm.ndcg(cfg)
        return {**{k: getattr(cfg, k) for k in TUNED}, "cold": cold, "warm": hot, "objective": (cold + hot) / 2}

    grid = []
    for a, d, k, kq, ka in itertools.product([0.0, 0.1, 0.3, 1.0], [0.5, 1.0, 2.0, 4.0], [1.0, 5.0, 10.0],
                                             [1.0, 3.0, 10.0], [None, 3.0, 10.0]):
        if a == 0 and ka is not None:
            continue  # за α = 0 параметр κ_α не впливає
        grid.append(evaluate(hybrid.HybridConfig(alpha=a, delta=d, kappa=k, kappa_prior=kq, kappa_alpha=ka)))
    grid.sort(key=lambda g: -g["objective"])
    best_content = next(g for g in grid if g["alpha"] >= 0.1)
    best_const = next(g for g in grid if g["alpha"] >= 0.1 and g["kappa_alpha"] is None)
    for label, g in (("найкраща", grid[0]), ("α ≥ 0.1", best_content), ("стала α", best_const)):
        print(f"  {label:9s}", g)
    sweep = [evaluate(replace(CFG, alpha=a)) for a in (0.0, 0.05, 0.1, 0.3, 1.0, 3.0)]
    return {"objective": "½·NDCG@10 холодного старту (n = 1…40) + ½·NDCG@10 «теплих» користувачів",
            "n_configs": len(grid), "top": grid[:10], "best": grid[0], "best_with_content": best_content,
            "best_const_alpha": best_const, "chosen": {k: getattr(CFG, k) for k in ("beta", *TUNED)},
            "alpha_sweep": sweep}


def e3_sensitivity(fit, val, scorer, sample):
    """Чутливість до κ (довіра до CF) та δ (пріор) у «теплому» сценарії."""
    def ndcg(**change):
        res = evaluate_users(scorer, sample, fit, val, "hybrid_adaptive", cfg=replace(CFG, **change))
        return res["summary"]["ndcg@10"]
    return {"kappa": [{"kappa": k, "ndcg@10": ndcg(kappa=k)} for k in (0.5, 1, 2, 5, 10, 20, 50)],
            "delta": [{"delta": d, "ndcg@10": ndcg(delta=d)} for d in (0.0, 0.5, 1.0, 2.0, 4.0, 8.0)]}


def e4_mmr(fit, val, scorer, sample):
    out = []
    for lam in (1.0, 0.95, 0.9, 0.85, 0.8, 0.7, 0.6, 0.5):
        s = evaluate_users(scorer, sample, fit, val, "hybrid_adaptive", mmr=lam)["summary"]
        out.append({"lambda": lam, **{k: s[k] for k in ("ndcg@10", "ild@10", "coverage@10", "novelty@10")}})
    return out


# ---------------------------------------------------------------- підсумкові оцінки (тестові дані)

def e1_methods(users, train, test, scorer):
    out, per_user = {}, {}
    for key, (label, kw) in METHODS.items():
        t = time.perf_counter()
        res = evaluate_users(scorer, users, train, test, key, **kw)
        out[key] = {"label": label, **res["summary"], "seconds": round(time.perf_counter() - t, 2)}
        per_user[key] = res["ndcg10_per_user"]
        print(f"  {label:34s} NDCG@10={out[key]['ndcg@10']:.4f}  P@10={out[key]['precision@10']:.4f}")
    base = per_user.pop("hybrid_adaptive")
    return {"methods": out, "significance_vs_hybrid_adaptive": compare({k: (base, v) for k, v in per_user.items()})}


def e2_cold_start(bench: ColdStartBench) -> dict:
    methods = {"popularity": {}, "cbf_sbert": {}, "ials": {},
               "hybrid_report": {"cfg": REPORT_CFG, "adaptive": False}, "hybrid_adaptive": {}}
    values = {m: [bench.per_user(bench.test, n, m, **kw) for n in COLD_NS] for m, kw in methods.items()}
    for m, v in values.items():
        print(f"  {m:16s} " + " ".join(f"{x.mean():.3f}" for x in v))
    pairs = {f"{other}@{n}": (values["hybrid_adaptive"][j], values[other][j])
             for j, n in enumerate(COLD_NS) for other in ("popularity", "ials")}
    return {"n_ratings": COLD_NS, "ndcg@10": {m: [float(x.mean()) for x in v] for m, v in values.items()},
            "n_users": len(values["popularity"][0]), "significance": compare(pairs),
            "labels": {"popularity": "Популярність", "cbf_sbert": "CBF (SBERT)", "ials": "CF (iALS)",
                       "hybrid_report": "Гібрид: ваги звіту", "hybrid_adaptive": "Гібрид: адаптивні ваги"}}


def e5_rating_prediction(data, train, test):
    """Прогноз оцінки: глобальне середнє, чисті зміщення μ + b_u + b_i (0 факторів) та Biased MF."""
    users = data.users
    ui = np.array([k for k, u in enumerate(users) for _ in test[u]])
    ii = np.array([i for u in users for i, _ in test[u]])
    true = np.array([r for u in users for _, r in test[u]])

    def errors(pred):
        return {"rmse": metrics.rmse(pred, true), "mae": metrics.mae(pred, true)}

    mu = np.mean([r for u in users for _, r in train[u]])
    out = {"baselines": {"global_mean": errors(np.full_like(true, mu))}, "factors": []}
    for k in (0, 2, 8, 16, 24, 32, 48):
        t = time.perf_counter()
        mf = fit_mf(data, train, users, MFConfig(factors=k))
        secs = round(time.perf_counter() - t, 2)
        row = errors(np.clip(mf.predict(ui, ii), 0.5, 5))
        if k == 0:
            out["baselines"]["bias_only"] = row
        else:
            out["factors"].append({"factors": k, **row, "train_seconds": secs, "train_rmse_curve": mf.train_rmse})
        print(f"  k={k:>2}: RMSE={row['rmse']:.4f}")
    return out


# ---------------------------------------------------------------- емоційна складова

TAG_MAP = {
    "joy": ["funny", "comedy", "hilarious", "humorous", "witty", "quirky", "screwball", "spoof", "feel-good"],
    "tenderness": ["romance", "romantic", "love story", "heartwarming", "touching", "sweet", "wedding"],
    "sadness": ["sad", "depressing", "tearjerker", "emotional", "holocaust", "death", "tragedy", "mental illness"],
    "fear": ["horror", "scary", "creepy", "ghosts", "zombies", "gothic", "disturbing", "stephen king"],
    "tension": ["suspense", "tense", "thriller", "action", "violence", "heist", "martial arts", "serial killer"],
    "wonder": ["sci-fi", "fantasy", "magic", "space", "aliens", "time travel", "superhero", "dreamlike",
               "visually stunning"],
    "inspiration": ["inspirational", "inspiring", "uplifting", "boxing", "sports", "true story"],
    "calm": ["beautiful", "slow", "cute", "family", "christmas", "cinematography"],
    "contemplation": ["thought-provoking", "philosophical", "philosophy", "psychology", "psychological",
                      "mindfuck", "cerebral", "social commentary", "dystopia", "surreal", "intelligent"],
}
STRONG = 0.4  # вага, від якої емоція вважається цільовою або небажаною для наміру (E10)


def e6_emotion_validation(data, tags):
    tagged = np.array(sorted(tags))
    out = []
    for k, code in enumerate(EMOTION_CODES):
        labels = np.array([int(bool(tags[i] & set(TAG_MAP[code]))) for i in tagged])
        row = {"emotion": code, "name": EMOTIONS[k].name, "positives": int(labels.sum()), "total": len(labels)}
        for name, M in (("text", data.emo_text), ("genre_prior", data.emo_prior), ("fused", data.emotions)):
            row[name] = metrics.roc_auc(M[tagged, k].astype(float), labels)
        out.append(row)
    macro = {n: float(np.nanmean([r[n] for r in out])) for n in ("text", "genre_prior", "fused")}
    print("  macro AUC:", {k: round(v, 3) for k, v in macro.items()})
    return {"per_emotion": out, "macro_auc": macro, "n_tagged_movies": len(tagged)}


def e7_context_classifier():
    res = {"tfidf": cross_validate(None)}
    enc = SbertEncoder.load(MODEL_DIR)
    if enc is not None:
        res["ensemble"] = cross_validate(enc)
    print("  accuracy:", {k: round(v["accuracy_mean"], 3) for k, v in res.items()})
    return res


def _context_masks(data, tags) -> dict:
    """Для кожного наміру: фільми з тегами цільових емоцій і фільми з тегами небажаних."""
    has = {c: np.array([bool(tags.get(i, set()) & set(TAG_MAP[c])) for i in range(data.n_items)])
           for c in EMOTION_CODES}
    masks = {}
    for ctx in CONTEXTS:
        want = [c for c, w in ctx.target.items() if w >= STRONG]
        avoid = [c for c, w in ctx.avoid.items() if w >= STRONG]
        masks[ctx.code] = (np.any([has[c] for c in want], axis=0),
                           np.any([has[c] for c in avoid], axis=0) if avoid else None)
    return masks


def e10_context_effect(data, tags, users, train, test, scorer, gammas) -> dict:
    """Чи змінює контекст видачу в потрібний бік і скільки це коштує в точності.

    Для кожного користувача й кожного з 8 намірів будується топ-10. Серед фільмів топ-10, які
    мають теги MovieLens, рахується частка з тегами цільових та небажаних емоцій наміру.
    Теги не використовуються під час побудови емоційних профілів, тому перевірка незалежна."""
    masks = _context_masks(data, tags)
    tagged = np.isin(np.arange(data.n_items), list(tags))
    cases = [(*to_arrays(train[u]), graded_gains(test[u])) for u in users if graded_gains(test[u])]
    curve, per_user, per_context = [], {}, {}
    for g in gammas:
        target = np.full((len(cases), len(CONTEXTS)), np.nan)
        avoid, ndcg = target.copy(), target.copy()
        for a, (idx, rv, gains) in enumerate(cases):
            for b, ctx in enumerate(CONTEXTS):
                top = np.array(scorer.rank("hybrid", idx, rv, 10, cfg=replace(CFG, gamma=g), context=ctx))
                ndcg[a, b] = metrics.ndcg_at_k(list(top), gains, 10)
                known = top[tagged[top]]
                if len(known):
                    want, bad = masks[ctx.code]
                    target[a, b] = want[known].mean()
                    if bad is not None:
                        avoid[a, b] = bad[known].mean()
        curve.append({"gamma": g, "target_share": float(np.nanmean(target)), "avoid_share": float(np.nanmean(avoid)),
                      "ndcg@10": float(ndcg.mean())})
        per_user[g] = {"target": np.nanmean(target, axis=1), "ndcg": ndcg.mean(axis=1)}
        per_context[g] = np.nanmean(target, axis=0)
        print("  " + "  ".join(f"{k}={v:.3f}" for k, v in curve[-1].items()))
    off, on = gammas[0], CFG.gamma
    return {"curve": curve, "n_users": len(cases), "chosen_gamma": on,
            "significance": compare({k: (per_user[on][k], per_user[off][k]) for k in ("target", "ndcg")}),
            "per_context": [{"context": c.code, "name": c.name, "without": float(per_context[off][i]),
                             "with": float(per_context[on][i])} for i, c in enumerate(CONTEXTS)]}


def main() -> None:
    t0 = time.perf_counter()
    data = Data()
    tags = data.tags()
    train, test = split(data.by_user)
    fit, val = split(train, seed=SEED + 1)
    n_ratings = sum(len(v) for v in data.by_user.values())
    print(f"Дані: {len(data.users)} користувачів, {data.n_items} фільмів, {n_ratings} оцінок")

    bench = ColdStartBench(data, train)
    held_out = set(bench.val)
    test_users = [u for u in data.users if u not in held_out]
    sample = [int(u) for u in np.random.default_rng(SEED).choice(data.users, 300, replace=False)]
    result = {"generated_at": datetime.now().isoformat(timespec="seconds"),
              "dataset": {"name": "MovieLens latest-small + TMDB", "users": len(data.users), "items": data.n_items,
                          "ratings": n_ratings, "density": n_ratings / (len(data.users) * data.n_items)},
              "protocol": {"split": "per-user random 80/20, train → fit/val 80/20", "seed": SEED,
                           "relevance": "rating ≥ 4.0", "gain": "r − 3 (r ≥ 3.5)", "ks": list(KS),
                           "n_test_users": len(test_users), "correction": "Holm",
                           "hybrid": asdict(CFG), "report_hybrid": asdict(REPORT_CFG)}}

    print("E8 підбір iALS (val)…")
    result["e8_ials_grid"] = e8_ials_grid(data, fit, val, sample)
    val_scorer = Scorer(data, fit, data.users)
    print("E9 калібрування ваг (val)…")
    result["e9_calibration"] = e9_calibration(bench, WarmValidation(val_scorer, data.users, fit, val))
    print("E3 чутливість, E4 MMR (val)…")
    result["e3_sensitivity"] = e3_sensitivity(fit, val, val_scorer, sample)
    result["e4_mmr"] = e4_mmr(fit, val, val_scorer, sample)
    print("E10 сітка γ (val)…")
    gamma_grid = e10_context_effect(data, tags, bench.val, fit, val, val_scorer,
                                    [0.0, 0.1, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6])

    scorer = Scorer(data, train, data.users)
    print("E1 методи (test)…")
    result["e1_methods"] = e1_methods(test_users, train, test, scorer)
    print("E2 холодний старт (test)…")
    result["e2_cold_start"] = e2_cold_start(bench)
    print("E10 емоційний контекст (test)…")
    context_users = [u for u in sample if u not in held_out]
    result["e10_context_effect"] = {
        **e10_context_effect(data, tags, context_users, train, test, scorer, [0.0, CFG.gamma]),
        "curve_val": gamma_grid["curve"]}
    print("E5 прогноз оцінок (test)…")
    result["e5_rating_prediction"] = e5_rating_prediction(data, train, test)
    print("E6 емоційна модель, E7 класифікатор…")
    result["e6_emotion_validation"] = e6_emotion_validation(data, tags)
    result["e7_context_classifier"] = e7_context_classifier()

    result["total_seconds"] = round(time.perf_counter() - t0, 1)
    (ARTIFACTS_DIR / "evaluation.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Готово за {result['total_seconds']} с → {ARTIFACTS_DIR / 'evaluation.json'}")


if __name__ == "__main__":
    main()

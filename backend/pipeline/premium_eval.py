"""Офлайн-оцінювання Premium-функцій на протоколі ``pipeline.evaluate``.

  E11. «Відкриття»: ціна в точності та виграш у новизні, покритті й пошуку
       релевантних маловідомих фільмів порівняно зі звичайною добіркою.
  E12. «Разом»: стратегії агрегації для груп із 2–4 користувачів — середнє (w = 0),
       «середнє без нещасних» (w = 0,5, як у застосунку), «найменш задоволений» (w = 1)
       та особиста добірка того, хто створює підбір.

Дані, поділ train/test (80/20 на користувача, seed 42) і релевантність (оцінка ≥ 4)
ті самі, що в E1; користувачі валідаційної частини холодного старту виключені.
Групи складаються з випадкових користувачів, тож це нижня оцінка: у справжніх компаніях
смаки зазвичай ближчі. Значущість — парний критерій Вілкоксона з поправкою Голма.

Результати → ``data/artifacts/premium_eval.json`` і ``docs/PREMIUM_EVAL.md``.
Запуск:  python -m pipeline.premium_eval
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from datetime import datetime

import numpy as np

from app.ml import hybrid, metrics
from app.services.engine import (DISCOVERY_POPULAR_QUANTILE, DISCOVERY_POPULARITY_PENALTY,
                                 GROUP_MISERY_WEIGHT)
from pipeline.bench import SEED, Data, Scorer, exclude, graded_gains, split, to_arrays
from pipeline.evaluate import compare
from pipeline.paths import ARTIFACTS_DIR

K = 10
GROUP_SIZES = (2, 3, 4)
GROUPS_PER_SIZE = 300
STRATEGIES = {"host": "Особиста добірка ініціатора", "average": "Середнє (w = 0)",
              "without_misery": f"Середнє без нещасних (w = {GROUP_MISERY_WEIGHT:g})".replace(".", ","), "least_misery": "Найменш задоволений (w = 1)"}
MISERY = {"average": 0.0, "without_misery": GROUP_MISERY_WEIGHT, "least_misery": 1.0}


def cold_validation_users(data: Data, n_val: int = 80, n_test: int = 120) -> set[int]:
    """Ті самі користувачі валідації холодного старту, що й у ``ColdStartBench``."""
    rng = np.random.default_rng(SEED)
    eligible = [u for u in data.users if len(data.by_user[u]) >= 60]
    return set(rng.choice(eligible, size=n_val + n_test, replace=False).tolist()[:n_val])


def top(scores: np.ndarray, k: int = K) -> list[int]:
    return list(np.argsort(-scores)[:k])


def e11_discovery(scorer: Scorer, users, train, test) -> dict:
    """Звичайна добірка проти «Відкриття» на тих самих користувачах."""
    per = {m: defaultdict(list) for m in ("usual", "discovery")}
    recommended = {m: set() for m in per}
    popular = None
    for u in users:
        rel = {i for i, r in test[u] if r >= 4.0}
        if not rel:
            continue
        idx, r = to_arrays(train[u])
        base = scorer.scores("hybrid", idx, r)
        adjusted, popular = hybrid.discovery_adjust(base, scorer.count, DISCOVERY_POPULAR_QUANTILE,
                                                    DISCOVERY_POPULARITY_PENALTY)
        adjusted = exclude(adjusted, idx)
        adjusted[popular] = -np.inf
        rankings = {"usual": top(exclude(base, idx)), "discovery": top(adjusted)}
        rel_tail = {i for i in rel if not popular[i]}
        gains = graded_gains(test[u])
        for m, ranked in rankings.items():
            p = per[m]
            p["precision@10"].append(metrics.precision_at_k(ranked, rel, K))
            p["recall@10"].append(metrics.recall_at_k(ranked, rel, K))
            p["ndcg@10"].append(metrics.ndcg_at_k(ranked, gains, K))
            p["novelty@10"].append(metrics.novelty(ranked, np.maximum(scorer.pop, 1e-4)))
            p["long_tail_share@10"].append(float(np.mean([not popular[i] for i in ranked])))
            p["median_ratings@10"].append(float(np.median(scorer.count[ranked])))
            p["tail_hit@10"].append(float(len(rel_tail & set(ranked)) > 0) if rel_tail else np.nan)
            recommended[m].update(ranked)
    summary = {m: {**{k: float(np.nanmean(v)) for k, v in p.items()},
                   "coverage@10": len(recommended[m]) / scorer.d.n_items} for m, p in per.items()}
    pairs = {k: (np.array(per["discovery"][k]), np.array(per["usual"][k]))
             for k in ("ndcg@10", "novelty@10", "long_tail_share@10")}
    tail = ~np.isnan(per["usual"]["tail_hit@10"])
    pairs["tail_hit@10"] = (np.array(per["discovery"]["tail_hit@10"])[tail], np.array(per["usual"]["tail_hit@10"])[tail])
    return {"n_users": len(per["usual"]["ndcg@10"]), "n_users_with_tail_relevant": int(tail.sum()),
            "popular_threshold_ratings": float(np.quantile(scorer.count[scorer.count > 0], DISCOVERY_POPULAR_QUANTILE)),
            "summary": summary, "significance_discovery_vs_usual": compare(pairs)}


def e12_groups(scorer: Scorer, users, train, test) -> dict:
    rng = np.random.default_rng(SEED)
    rel = {u: {i for i, r in test[u] if r >= 4.0} for u in users}
    eligible = [u for u in users if rel[u]]
    z = {u: hybrid.zscore(scorer.scores("hybrid", *to_arrays(train[u]))) for u in eligible}
    out = {}
    for size in GROUP_SIZES:
        per = {s: defaultdict(list) for s in STRATEGIES}
        for _ in range(GROUPS_PER_SIZE):
            members = [int(u) for u in rng.choice(eligible, size=size, replace=False)]
            blocked = np.unique(np.concatenate([to_arrays(train[u])[0] for u in members]))
            Z = np.vstack([z[u] for u in members])
            catalog = [np.sort(np.delete(z[u], blocked)) for u in members]  # для процентилів
            rankings = {"host": top(exclude(Z[0], blocked))}
            rankings.update({s: top(exclude(hybrid.group_aggregate(Z, w), blocked)) for s, w in MISERY.items()})
            for s, ranked in rankings.items():
                prec = [metrics.precision_at_k(ranked, rel[u], K) for u in members]
                pct = [float(np.mean(np.searchsorted(c, z[u][ranked], side="right"))) / len(c)
                       for u, c in zip(members, catalog)]
                per[s]["mean_precision@10"].append(float(np.mean(prec)))
                per[s]["min_precision@10"].append(float(np.min(prec)))
                per[s]["all_members_hit@10"].append(float(all(p > 0 for p in prec)))
                per[s]["min_member_percentile@10"].append(float(np.min(pct)))
        out[str(size)] = {
            "summary": {s: {k: float(np.mean(v)) for k, v in p.items()} for s, p in per.items()},
            "significance": compare({
                f"without_misery_vs_{b}:{k}": (np.array(per["without_misery"][k]), np.array(per[b][k]))
                for b in ("host", "average") for k in ("mean_precision@10", "min_precision@10", "min_member_percentile@10")}),
        }
    return {"groups_per_size": GROUPS_PER_SIZE, "strategies": STRATEGIES, "by_size": out}


# ---------------------------------------------------------------- звіт

def _f(x: float, d: int = 4) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}".replace(".", ",") + " %"


def _p(p: float) -> str:
    return "< 0,001" if p < 0.001 else _f(p, 3)


def report(res: dict) -> str:
    e11, e12 = res["e11_discovery"], res["e12_groups"]
    u, d = e11["summary"]["usual"], e11["summary"]["discovery"]
    sig = e11["significance_discovery_vs_usual"]
    lines = [
        "# Офлайн-оцінювання Premium-функцій",
        "",
        f"Згенеровано `python -m pipeline.premium_eval` {res['generated_at'][:10]} з `data/artifacts/premium_eval.json`.",
        "Протокол той самий, що в [METHODOLOGY.md](METHODOLOGY.md): MovieLens, поділ 80/20 на користувача, seed 42,",
        "релевантні — приховані оцінки ≥ 4, модель — адаптивний гібрид, навчений на train-частині.",
        "",
        "## E11. Режим «Відкриття»",
        "",
        f"Користувачів: {e11['n_users']}. Фільми, які мають понад {_f(e11['popular_threshold_ratings'], 0)} оцінок спільноти",
        "(75-й процентиль серед оцінених фільмів), виключаються.",
        "",
        "| Показник @10 | Звичайна добірка | «Відкриття» |",
        "|---|---|---|",
        f"| NDCG | {_f(u['ndcg@10'])} | {_f(d['ndcg@10'])} |",
        f"| Precision | {_f(u['precision@10'])} | {_f(d['precision@10'])} |",
        f"| Новизна, біт | {_f(u['novelty@10'], 2)} | {_f(d['novelty@10'], 2)} |",
        f"| Частка маловідомих фільмів | {_pct(u['long_tail_share@10'])} | {_pct(d['long_tail_share@10'])} |",
        f"| Медіана оцінок спільноти у фільму | {_f(u['median_ratings@10'], 0)} | {_f(d['median_ratings@10'], 0)} |",
        f"| Покриття каталогу | {_pct(u['coverage@10'])} | {_pct(d['coverage@10'])} |",
        f"| Знайдено хоча б один релевантний маловідомий фільм¹ | {_pct(u['tail_hit@10'])} | {_pct(d['tail_hit@10'])} |",
        "",
        f"¹ Серед {e11['n_users_with_tail_relevant']} користувачів, у яких такі фільми є в тестовій частині.",
        "",
        "| Різниця «Відкриття» − звичайна | Δ | 95 % ДІ | p (Голм) |",
        "|---|---|---|---|",
    ]
    for k, v in sig.items():
        lo, hi = v["ci95"]
        lines.append(f"| {k} | {_f(v['mean_diff'])} | [{_f(lo)}; {_f(hi)}] | {_p(v['p_holm'])} |")
    lines += [
        "",
        "**Як читати.** «Відкриття» свідомо жертвує точністю на популярних фільмах: саме їх користувач, найімовірніше,",
        "уже бачив, і саме вони домінують у тестовій вибірці MovieLens. Натомість режим частіше знаходить релевантні",
        "маловідомі фільми, яких звичайна добірка майже не показує, і розширює покриття каталогу.",
        "",
        "## E12. «Разом»: стратегії агрегації для групи",
        "",
        f"Для кожного розміру групи — {e12['groups_per_size']} випадкових груп. Фільми, які хтось із групи оцінив у train-частині,",
        "виключаються. Останній стовпець — середній процентиль фільмів добірки у власному рейтингу каталогу",
        "для найменш задоволеного учасника групи (100 % — його найкращі фільми).",
        "",
    ]
    names = e12["strategies"]
    for size, block in e12["by_size"].items():
        lines += [f"### Група з {size} осіб", "",
                  "| Стратегія | Precision, середнє | Precision, найменш задоволений | Усі мають влучання | Процентиль для найменш задоволеного |",
                  "|---|---|---|---|---|"]
        for s, m in block["summary"].items():
            lines.append(f"| {names[s]} | {_f(m['mean_precision@10'])} | {_f(m['min_precision@10'])} | "
                         f"{_pct(m['all_members_hit@10'])} | {_pct(m['min_member_percentile@10'])} |")
        lines += ["", "| Порівняння (середнє без нещасних − інша) | Δ | 95 % ДІ | p (Голм) |", "|---|---|---|---|"]
        for k, v in block["significance"].items():
            lo, hi = v["ci95"]
            lines.append(f"| {k} | {_f(v['mean_diff'])} | [{_f(lo)}; {_f(hi)}] | {_p(v['p_holm'])} |")
        lines.append("")
    lines += _group_conclusion(e12) + [
        "**Обмеження.** Групи складено з випадкових користувачів MovieLens, а не з реальних компаній; релевантність",
        "оцінено для кожного учасника окремо, бо спільних оцінок групи в даних немає. Числа — нижня межа: у справжніх",
        "компаніях смаки ближчі, а точність абсолютна низька через розрідженість MovieLens (як і в E1).",
        "",
    ]
    return "\n".join(lines)


def _group_conclusion(e12: dict) -> list[str]:
    """Висновок за E12, обчислений з результатів, щоб текст не розходився з числами."""
    blocks = e12["by_size"].values()
    pct = "min_member_percentile@10"
    host = [b["summary"]["host"][pct] for b in blocks]
    group = [b["summary"][s][pct] for b in blocks for s in MISERY]
    vs_host = [b["significance"][f"without_misery_vs_host:{pct}"] for b in blocks]
    vs_avg_pct = [b["significance"][f"without_misery_vs_average:{pct}"] for b in blocks]
    vs_avg_mean = [b["significance"]["without_misery_vs_average:mean_precision@10"] for b in blocks]

    def rng(xs, f=_pct):
        return f"{f(min(xs))}…{f(max(xs))}"

    def pp(cs):  # різниця процентилів у відсоткових пунктах
        xs = [c["mean_diff"] * 100 for c in cs]
        return f"на {_f(min(xs), 1)}…{_f(max(xs), 1)} в. п."

    def sig(cs):
        n = sum(c["significant"] for c in cs)
        return "значуще для всіх розмірів груп" if n == len(cs) else f"значуще для {n} з {len(cs)} розмірів груп"

    return [
        "**Висновки.**",
        "",
        f"* Особиста добірка ініціатора погано підходить найменш задоволеному учасникові: середній процентиль "
        f"її фільмів для нього {rng(host)}, у групових стратегій — {rng(group)}. Перевага «середнього без нещасних» "
        f"над особистою добіркою — {pp(vs_host)}, {sig(vs_host)}.",
        f"* Між груповими стратегіями різниця мала. «Середнє без нещасних» краще за просте середнє для найменш "
        f"задоволеного учасника ({pp(vs_avg_pct)}, {sig(vs_avg_pct)}), "
        f"але трохи поступається в середній точності ({rng([c['mean_diff'] for c in vs_avg_mean], lambda x: _f(x))}, "
        f"{sig(vs_avg_mean)}).",
        f"* Отже, w = {_f(GROUP_MISERY_WEIGHT, 1)} — обґрунтований компроміс між інтересами групи загалом і найменш "
        "задоволеного учасника, але не однозначний переможець. Точніше налаштувати w можна лише на даних справжніх компаній.",
        "",
    ]


def main() -> None:
    t0 = time.perf_counter()
    data = Data()
    train, test = split(data.by_user)
    held_out = cold_validation_users(data)
    users = [u for u in data.users if u not in held_out]
    scorer = Scorer(data, train, data.users)
    print("E11 «Відкриття»…")
    e11 = e11_discovery(scorer, users, train, test)
    print(f"  NDCG@10 {e11['summary']['usual']['ndcg@10']:.4f} → {e11['summary']['discovery']['ndcg@10']:.4f}; "
          f"tail hit {e11['summary']['usual']['tail_hit@10']:.3f} → {e11['summary']['discovery']['tail_hit@10']:.3f}")
    print("E12 «Разом»…")
    e12 = e12_groups(scorer, users, train, test)
    for size, block in e12["by_size"].items():
        mins = {s: round(m["min_precision@10"], 4) for s, m in block["summary"].items()}
        print(f"  {size} особи: min P@10 {mins}")
    res = {"generated_at": datetime.now().isoformat(timespec="seconds"), "seed": SEED,
           "params": {"discovery_quantile": DISCOVERY_POPULAR_QUANTILE, "discovery_penalty": DISCOVERY_POPULARITY_PENALTY,
                      "group_misery_weight": GROUP_MISERY_WEIGHT},
           "e11_discovery": e11, "e12_groups": e12, "total_seconds": round(time.perf_counter() - t0, 1)}
    (ARTIFACTS_DIR / "premium_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    docs = ARTIFACTS_DIR.parents[2] / "docs" / "PREMIUM_EVAL.md"
    docs.write_text(report(res), encoding="utf-8")
    print(f"Готово за {res['total_seconds']} с → {docs}")


if __name__ == "__main__":
    main()

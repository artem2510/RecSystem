"""Звіт про параметри моделі та їх походження → docs/CALIBRATION.md.

Усі числа беруться з ``data/artifacts/evaluation.json`` і з конфігурацій у коді, тому документ
завжди відповідає останньому запуску ``python -m pipeline.evaluate``.

Запуск:  python -m pipeline.calibration_report
"""
from __future__ import annotations

import json
from pathlib import Path

from app.ml.hybrid import HybridConfig
from app.ml.mf import IALSConfig, MFConfig
from pipeline.bench import REPORT_CFG
from pipeline.build_features import LAMBDA_TEXT, TAU
from pipeline.paths import ARTIFACTS_DIR

OUT = Path(__file__).resolve().parents[2] / "docs" / "CALIBRATION.md"


def f(x: float, n: int = 4) -> str:
    return f"{x:.{n}f}".replace(".", ",")


def num(x) -> str:
    return "—" if x is None else (f"{x:g}".replace(".", ",") if isinstance(x, float) else str(x))


def main() -> None:
    e = json.loads((ARTIFACTS_DIR / "evaluation.json").read_text(encoding="utf-8"))
    cfg, ials, mf = HybridConfig(), IALSConfig(), MFConfig()
    e9, e8, e4, e10, e5 = (e["e9_calibration"], e["e8_ials_grid"], e["e4_mmr"], e["e10_context_effect"],
                           e["e5_rating_prediction"])
    best, const = e9["best"], e9["best_const_alpha"]
    lam = next(r for r in e4 if r["lambda"] == cfg.mmr_lambda)
    lam1 = next(r for r in e4 if r["lambda"] == 1.0)
    g_val = {round(r["gamma"], 2): r for r in e10["curve_val"]}
    mf_rows = {r["factors"]: r for r in e5["factors"]}
    gm, gc = g_val[cfg.gamma], g_val[REPORT_CFG.gamma]

    lines = [
        "# Параметри моделі та їх калібрування",
        "",
        "Матеріал до табл. 2.1. Документ згенеровано командою `python -m pipeline.calibration_report` з результатів запуску",
        f"`python -m pipeline.evaluate` від **{e['generated_at'].replace('T', ' ')}** (seed = {e['protocol']['seed']}, "
        f"тривалість {num(e['total_seconds'])} с). Повний журнал запуску — [evaluate.log](../backend/data/artifacts/evaluate.log),",
        "усі числа — [evaluation.json](../backend/data/artifacts/evaluation.json). Повторний запуск дає ті самі значення.",
        "",
        "Калібрування виконано **лише на валідаційній частині** даних (train → fit/val 80/20, окремі 80 валідаційних користувачів",
        "холодного старту); тестові користувачі в підборі не брали участі.",
        "",
        "## 1. Параметри гібридної моделі",
        "",
        "| Параметр | Значення | Зміст | Як обрано | Підтвердження |",
        "|---|---|---|---|---|",
        f"| α | {num(cfg.alpha)} | початкова вага контентної складової | калібрування E9 | найкраще J = {f(best['objective'])} серед "
        f"{e9['n_configs']} конфігурацій |",
        f"| κ_α | {num(cfg.kappa_alpha)} | швидкість згасання контентної ваги | калібрування E9 | те саме |",
        f"| δ | {num(cfg.delta)} | початкова вага пріору якості | калібрування E9 | те саме |",
        f"| κ_q | {num(cfg.kappa_prior)} | швидкість згасання пріору | калібрування E9 | те саме |",
        f"| κ | {num(cfg.kappa)} | кількість оцінок, за якої довіра до CF досягає половини | калібрування E9 | те саме |",
        f"| β | {num(cfg.beta)} | асимптотична вага CF | фіксовано як одиниця масштабу | ваги нормуються, тому β = 1 лише задає шкалу для α і δ |",
        f"| γ | {num(cfg.gamma)} | частка емоційного контексту | експертно за кривою E10 (валідація) | частка цільових емоцій "
        f"{f(gm['target_share'], 3)}, небажаних {f(gm['avoid_share'], 3)}, NDCG@10 {f(gm['ndcg@10'], 3)} |",
        f"| λ (MMR) | {num(cfg.mmr_lambda)} | баланс точності й різноманітності | правило E4: найбільша різноманітність за втрати NDCG ≤ 5 % | "
        f"NDCG@10 {f(lam['ndcg@10'], 3)} проти {f(lam1['ndcg@10'], 3)} (−{f((1 - lam['ndcg@10'] / lam1['ndcg@10']) * 100, 1)} %), "
        f"ILD {f(lam1['ild@10'], 3)} → {f(lam['ild@10'], 3)} |",
        f"| κ_c | {num(cfg.kappa_content)} | перехід від жанрів до текстового профілю | експертно, не калібрувався | — |",
        "",
        "Цільова функція E9: " + e9["objective"] + ", обмеження α ≥ 0,1 (зберігає пояснення «схоже на фільм, який вам сподобався»).",
        "Сітка: α ∈ {0; 0,1; 0,3; 1}, δ ∈ {0,5; 1; 2; 4}, κ ∈ {1; 5; 10}, κ_q ∈ {1; 3; 10}, κ_α ∈ {стала; 3; 10}.",
        "",
        "### Найкращі конфігурації E9",
        "",
        "| № | α | δ | κ | κ_q | κ_α | NDCG@10 холодний старт | NDCG@10 «теплі» | J |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, g in enumerate(e9["top"][:6], 1):
        lines.append(f"| {i} | {num(g['alpha'])} | {num(g['delta'])} | {num(g['kappa'])} | {num(g['kappa_prior'])} | "
                     f"{num(g['kappa_alpha']) if g['kappa_alpha'] is not None else 'стала'} | {f(g['cold'])} | {f(g['warm'])} | "
                     f"{f(g['objective'])} |")
    lines += [
        f"| найкраща зі сталою α | {num(const['alpha'])} | {num(const['delta'])} | {num(const['kappa'])} | "
        f"{num(const['kappa_prior'])} | стала | {f(const['cold'])} | {f(const['warm'])} | {f(const['objective'])} |",
        "",
        "Чутливість до α (решта параметрів — обрані):",
        "",
        "| α | " + " | ".join(num(r["alpha"]) for r in e9["alpha_sweep"]) + " |",
        "|---|" + "---|" * len(e9["alpha_sweep"]),
        "| J | " + " | ".join(f(r["objective"]) for r in e9["alpha_sweep"]) + " |",
        "",
        "## 2. Ваги зі звіту з переддипломної практики",
        "",
        f"У звіті: **α = {num(REPORT_CFG.alpha)}** (контент), **β = {num(REPORT_CFG.beta)}** (CF), **γ = {num(REPORT_CFG.gamma)}** (емоції),",
        "ваги сталі. Саме ці значення використано як базовий варіант «Гібрид: ваги звіту». Без обраного наміру емоційної",
        f"складової немає, тому α і β нормуються на свою суму ({f(REPORT_CFG.alpha / (REPORT_CFG.alpha + REPORT_CFG.beta))} і "
        f"{f(REPORT_CFG.beta / (REPORT_CFG.alpha + REPORT_CFG.beta))}).",
        "",
        f"Для γ на валідації: γ = {num(REPORT_CFG.gamma)} дає частку цільових емоцій {f(gc['target_share'], 3)} і NDCG@10 "
        f"{f(gc['ndcg@10'], 3)}; обране γ = {num(cfg.gamma)} — {f(gm['target_share'], 3)} і {f(gm['ndcg@10'], 3)}.",
        "",
        "## 3. Колаборативні моделі",
        "",
        "| Параметр | Значення | Як обрано | Підтвердження |",
        "|---|---|---|---|",
        f"| iALS: фактори f | {ials.factors} | сітка E8, 18 конфігурацій | найкращий NDCG@10 на валідації {f(e8['best']['ndcg@10'])} |",
        f"| iALS: регуляризація λ_r | {num(ials.reg)} | сітка E8 | те саме |",
        f"| iALS: довіра a | {num(ials.alpha)} | сітка E8 | те саме |",
        f"| iALS: ітерації | {ials.iterations} | фіксовано | у сітці E8 — 10 ітерацій |",
        f"| MF: фактори | {mf.factors} | фіксовано, не калібрувалось | E5: RMSE {f(mf_rows[mf.factors]['rmse'])}; найкраще "
        f"{f(mf_rows[48]['rmse'])} за 48 факторів |",
        f"| MF: регуляризація | {num(mf.reg)} | фіксовано, не калібрувалась | — |",
        "",
        "## 4. Інші фіксовані значення",
        "",
        "Їх не калібрували; у записці їх слід подавати як експертно обрані.",
        "",
        "| Параметр | Значення | Де |",
        "|---|---|---|",
        f"| Частка тексту в емоційному профілі | {num(LAMBDA_TEXT)} (жанри — {num(round(1 - LAMBDA_TEXT, 2))}) | `pipeline/build_features.py` |",
        f"| Крутизна сигмоїди емоцій | {num(TAU)} | `pipeline/build_features.py` |",
        "| Згладжування байєсівської середньої | 10 оцінок | `ml/hybrid.py`, `bayesian_quality` |",
        "| Згладжування жанрової схильності | 3 оцінки | `ml/hybrid.py`, `genre_affinity` |",
        "| Пул кандидатів MMR | 6·K | `ml/hybrid.py`, `mmr_rerank` |",
        "| Неявні сигнали в профілі | список +0,5; «не цікавить» −1; перегляд до +0,3 | `services/engine.py` |",
        "| Перенавчання | кожні 25 нових оцінок | `core/config.py` |",
        "| «Відкриття»: межа популярності та штраф | 75-й процентиль кількості оцінок; 0,5·σ | `services/engine.py` (оцінка — E11, [PREMIUM_EVAL.md](PREMIUM_EVAL.md)) |",
        "| «Разом»: частка найменш задоволеного w | 0,5 | `services/engine.py` (оцінка — E12, [PREMIUM_EVAL.md](PREMIUM_EVAL.md)) |",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()

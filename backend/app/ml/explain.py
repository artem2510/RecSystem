"""Explanation Engine: інтерпретовані пояснення рекомендацій (FR-06).

Пояснення будується пост-хок із внеску кожної складової гібридної моделі
w'_k · s_k (адитивна декомпозиція оцінки, аналог SHAP для лінійної моделі)
та з доказів, що лежать в основі складових:
  * контентна — найближчий за змістом фільм, який користувач оцінив високо,
    і жанри з найвищою схильністю;
  * колаборативна — прогноз оцінки та середня оцінка «сусідів» за смаком;
  * емоційна — домінантні емоції фільму, що збігаються з цільовими емоціями наміру;
  * пріор якості — середня оцінка та кількість глядачів (для нових користувачів).
"""
from __future__ import annotations

from app.ml.emotions import CONTEXT_BY_CODE, EMOTIONS, EMOTION_INDEX


def plural_uk(n: int, one: str, few: str, many: str) -> str:
    """Українська форма іменника після числівника: 1 глядач, 3 глядачі, 5 глядачів."""
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


HIGH_MEAN = 3.7  # середня оцінка, від якої фільм доречно назвати високо оціненим

EMOTION_GENITIVE = {
    "joy": "радість", "tenderness": "ніжність", "sadness": "смуток", "fear": "страх",
    "tension": "напруга", "wonder": "відчуття дива", "inspiration": "натхнення",
    "calm": "спокій", "contemplation": "роздуми",
}


def _stars(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".")


def build_explanation(*, weights: dict, components: dict, quality: float, community: dict,
                      matched_genres: list[str], liked_neighbor: dict | None,
                      predicted_rating: float | None, neighbor_evidence: dict | None,
                      context: str | None, item_emotions) -> dict:
    contrib = {
        "content": weights["alpha"] * components["content"],
        "collaborative": weights["beta"] * (components["collaborative"] or 0.0),
        "emotion": weights["gamma"] * (components["emotion"] or 0.0),
        "quality": weights["delta"] * quality,
    }
    reasons: list[dict] = []

    if liked_neighbor and liked_neighbor["similarity"] > 0.45:
        reasons.append({"type": "content",
                        "text": f"За змістом схожий на «{liked_neighbor['title']}», "
                                f"який ви оцінили на {_stars(liked_neighbor['rating'])}★"})
    if matched_genres:
        reasons.append({"type": "content",
                        "text": "Відповідає вашим улюбленим жанрам: " + ", ".join(matched_genres[:3])})
    if predicted_rating is not None and weights["beta"] > 0:
        txt = f"Прогноз вашої оцінки — {_stars(round(predicted_rating * 2) / 2)}★"
        if neighbor_evidence and neighbor_evidence["count"] >= 3:
            n = neighbor_evidence["count"]
            txt += (f"; {n} {plural_uk(n, 'глядач', 'глядачі', 'глядачів')} зі схожим смаком "
                    f"{'оцінив' if plural_uk(n, 1, 2, 2) == 1 else 'оцінили'} "
                    f"в середньому на {neighbor_evidence['mean']:.1f}★")
        reasons.append({"type": "collaborative", "text": txt})

    matched_emotions: list[str] = []
    if context and context in CONTEXT_BY_CODE:
        ctx = CONTEXT_BY_CODE[context]
        ranked = sorted(ctx.target, key=lambda e: -item_emotions[EMOTION_INDEX[e]] * ctx.target[e])
        matched_emotions = [e for e in ranked if item_emotions[EMOTION_INDEX[e]] >= 0.5][:2]
        if matched_emotions:
            names = " і ".join(EMOTION_GENITIVE[e] for e in matched_emotions)
            reasons.append({"type": "emotion",
                            "text": f"Пасує до наміру «{ctx.name}»: переважають {names}"})

    voters = f"{community['count']} {plural_uk(community['count'], 'глядача', 'глядачів', 'глядачів')}"
    label = "Високо оцінений спільнотою" if community["mean"] >= HIGH_MEAN else "Оцінка спільноти"
    reasons.append({"type": "quality", "text": f"{label}: {community['mean']:.1f}★ від {voters}"})

    main = max(contrib, key=contrib.get)
    summary = next((r["text"] for r in reasons if r["type"] == main), reasons[0]["text"])

    return {
        "summary": summary,
        "reasons": reasons,
        "dominant_factor": main,
        "contributions": {k: round(v, 4) for k, v in contrib.items()},
        "predicted_rating": round(predicted_rating, 2) if predicted_rating is not None else None,
        "because_you_liked": liked_neighbor,
        "matched_genres": matched_genres,
        "matched_emotions": [{"code": e, "name": EMOTIONS[EMOTION_INDEX[e]].name} for e in matched_emotions],
    }

"""Емоційна модель контенту та контексти перегляду.

Кожен фільм описується вектором інтенсивностей e_i ∈ [0, 1]^9 за дев'ятьма
емоційними вимірами (адаптація колеса емоцій Плутчика до кіноконтенту).
Контекст перегляду c (намір користувача) задається цільовим вектором t_c
та вектором небажаних емоцій a_c. Емоційна відповідність:

    E(i, c) = clip( cos(e_i, t_c) − μ · (e_i · a_c) / ‖a_c‖₁ , 0, 1 )

Штраф μ реалізує ідею теорії управління настроєм (Zillmann, 1988): людина,
яка хоче «розслабитися», уникає контенту з високою напругою чи страхом.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Emotion:
    code: str
    name: str
    color: str
    # Опис-прототип для zero-shot класифікації SBERT (англійською,
    # бо англомовні описи TMDB повніші й послідовніші).
    prototype: str


EMOTIONS: list[Emotion] = [
    Emotion("joy", "Радість", "#E9B949",
            "a funny, cheerful, lighthearted comedy full of laughter, jokes, fun and good humor"),
    Emotion("tenderness", "Ніжність", "#E07A8B",
            "a romantic, tender, heartwarming story about love, affection, family and relationships"),
    Emotion("sadness", "Смуток", "#6C8EBF",
            "a sad, melancholic, tragic tearjerker about loss, grief, death, illness and heartbreak"),
    Emotion("fear", "Страх", "#7B5EA7",
            "a scary, terrifying, creepy horror film with monsters, ghosts, demons, killers and dread"),
    Emotion("tension", "Напруга", "#D0603F",
            "a tense, suspenseful, intense thriller with danger, crime, chases, fights, violence and survival"),
    Emotion("wonder", "Диво", "#3FA7A0",
            "a magical, fantastical, awe-inspiring epic adventure through imaginative worlds, "
            "space and mythical creatures"),
    Emotion("inspiration", "Натхнення", "#8DB255",
            "an inspiring, uplifting, triumphant true story of courage, hope, perseverance, dreams and achievement"),
    Emotion("calm", "Спокій", "#9AA9A0",
            "a calm, gentle, cozy, slow-paced, peaceful and soothing slice-of-life story"),
    Emotion("contemplation", "Роздуми", "#A08C6B",
            "a thought-provoking, philosophical, cerebral, mind-bending drama about identity, "
            "society, morality and the meaning of life"),
]
EMOTION_CODES = [e.code for e in EMOTIONS]
EMOTION_INDEX = {c: i for i, c in enumerate(EMOTION_CODES)}
N_EMOTIONS = len(EMOTIONS)


@dataclass(frozen=True)
class ViewingContext:
    code: str
    name: str
    description: str
    target: dict[str, float]
    avoid: dict[str, float] = field(default_factory=dict)

    def target_vector(self) -> np.ndarray:
        return _vec(self.target)

    def avoid_vector(self) -> np.ndarray:
        return _vec(self.avoid)


def _vec(d: dict[str, float]) -> np.ndarray:
    v = np.zeros(N_EMOTIONS)
    for k, w in d.items():
        v[EMOTION_INDEX[k]] = w
    return v


CONTEXTS: list[ViewingContext] = [
    ViewingContext("uplifting", "Підняти настрій", "Легкі, світлі історії, після яких хочеться посміхатися",
                   {"joy": 1.0, "inspiration": 0.55, "tenderness": 0.3, "wonder": 0.3},
                   {"sadness": 0.9, "fear": 1.0, "tension": 0.4}),
    ViewingContext("relax", "Розслабитися", "Спокійне кіно без зайвої напруги — для вечора після важкого дня",
                   {"calm": 1.0, "joy": 0.6, "tenderness": 0.45},
                   {"fear": 1.0, "tension": 0.85, "sadness": 0.5}),
    ViewingContext("thrill", "Гострі відчуття", "Напружені сюжети, погоні, загадки та адреналін",
                   {"tension": 1.0, "fear": 0.45, "wonder": 0.25},
                   {"calm": 0.7, "tenderness": 0.3}),
    ViewingContext("inspire", "Надихнутися", "Історії про силу волі, мрії та подолання перешкод",
                   {"inspiration": 1.0, "wonder": 0.4, "contemplation": 0.35, "tenderness": 0.2},
                   {"fear": 0.8}),
    ViewingContext("romance", "Романтичний вечір", "Кіно про почуття — для перегляду удвох",
                   {"tenderness": 1.0, "joy": 0.45, "calm": 0.2},
                   {"fear": 1.0, "tension": 0.5}),
    ViewingContext("catharsis", "Емоційне розвантаження", "Глибокі драми, які дозволяють прожити сильні емоції",
                   {"sadness": 1.0, "tenderness": 0.5, "contemplation": 0.4},
                   {"joy": 0.3}),
    ViewingContext("escape", "Втекти від реальності", "Фантастичні світи, магія та епічні пригоди",
                   {"wonder": 1.0, "tension": 0.3, "joy": 0.3},
                   {"sadness": 0.3}),
    ViewingContext("think", "Подумати", "Інтелектуальне кіно, яке залишає питання після титрів",
                   {"contemplation": 1.0, "tension": 0.3, "sadness": 0.25},
                   {"joy": 0.3}),
]
CONTEXT_BY_CODE = {c.code: c for c in CONTEXTS}

# Апріорні емоційні профілі жанрів TMDB (експертна розмітка).
# Використовуються як байєсівський пріор при поєднанні з NLP-оцінкою опису.
GENRE_EMOTION_PRIOR: dict[int, dict[str, float]] = {
    28: {"tension": 0.9, "wonder": 0.3, "joy": 0.2},                       # Бойовик
    12: {"wonder": 0.8, "tension": 0.5, "joy": 0.4, "inspiration": 0.3},  # Пригоди
    16: {"joy": 0.7, "wonder": 0.7, "tenderness": 0.4, "calm": 0.3},      # Анімація
    35: {"joy": 1.0, "calm": 0.35, "tenderness": 0.2},                    # Комедія
    80: {"tension": 0.8, "contemplation": 0.35},                          # Кримінал
    99: {"contemplation": 0.8, "inspiration": 0.4, "calm": 0.3},          # Документальний
    18: {"sadness": 0.55, "contemplation": 0.6, "tenderness": 0.35},      # Драма
    10751: {"joy": 0.6, "tenderness": 0.6, "calm": 0.5, "wonder": 0.3},   # Сімейний
    14: {"wonder": 1.0, "tension": 0.3, "joy": 0.3},                      # Фентезі
    36: {"contemplation": 0.6, "inspiration": 0.45, "sadness": 0.4},      # Історичний
    27: {"fear": 1.0, "tension": 0.7},                                    # Жахи
    10402: {"joy": 0.6, "inspiration": 0.6, "tenderness": 0.4},           # Музика
    9648: {"tension": 0.7, "contemplation": 0.55, "fear": 0.3},           # Детектив
    10749: {"tenderness": 1.0, "joy": 0.4, "sadness": 0.2},               # Мелодрама
    878: {"wonder": 0.8, "contemplation": 0.55, "tension": 0.5},          # Фантастика
    10770: {"calm": 0.4, "tenderness": 0.3},                              # Телефільм
    53: {"tension": 1.0, "fear": 0.4},                                    # Трилер
    10752: {"tension": 0.7, "sadness": 0.65, "inspiration": 0.35},        # Військовий
    37: {"tension": 0.6, "wonder": 0.3, "contemplation": 0.3},            # Вестерн
}


def genre_prior(genre_ids: list[int]) -> np.ndarray:
    """Середній апріорний емоційний вектор за жанрами фільму."""
    vecs = [_vec(GENRE_EMOTION_PRIOR[g]) for g in genre_ids if g in GENRE_EMOTION_PRIOR]
    if not vecs:
        return np.full(N_EMOTIONS, 0.2)
    return np.clip(np.mean(vecs, axis=0), 0.0, 1.0)


def context_match(emotions: np.ndarray, context: ViewingContext, mu: float = 0.5) -> np.ndarray:
    """E(i, c) для матриці емоцій (n × 9) або одного вектора (9,)."""
    e = np.atleast_2d(emotions)
    t = context.target_vector()
    a = context.avoid_vector()
    norms = np.linalg.norm(e, axis=1) * np.linalg.norm(t)
    cos = np.divide(e @ t, norms, out=np.zeros(len(e)), where=norms > 0)
    penalty = (e @ a) / a.sum() if a.sum() > 0 else 0.0
    score = np.clip(cos - mu * penalty, 0.0, 1.0)
    return score if emotions.ndim == 2 else score[0]

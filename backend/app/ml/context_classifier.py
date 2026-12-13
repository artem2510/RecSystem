"""Визначення контексту перегляду з вільного тексту користувача.

Ансамбль двох моделей:
  1. Мультиноміальна логістична регресія над символьними n-грамами TF-IDF
     (2–5) — стійка до відмінків і словотворення української мови.
  2. (опційно) Семантичний kNN-центроїдний класифікатор у просторі SBERT:
     P_sbert(c|q) = softmax_c( cos(emb(q), centroid_c) / τ ).
Підсумкова ймовірність — середнє двох розподілів.

Додатково з запиту вилучаються явні згадки жанрів (лексикон основ),
які сервіс використовує як фільтр-підсилення.
"""
from __future__ import annotations

import re

import numpy as np

from app.ml.emotions import CONTEXT_BY_CODE, context_match, genre_prior
from app.ml.text import SoftmaxRegression, TfidfVectorizer, stratified_kfold

SEED_PHRASES: dict[str, list[str]] = {
    "uplifting": [
        "хочу щось веселе", "підніміть мені настрій", "мені сумно, хочу підбадьоритися",
        "щось позитивне і світле", "весела комедія на вечір", "хочеться посміятися",
        "легкий фільм щоб посміхатися", "добре кіно з гумором", "щось кумедне",
        "поганий день, потрібен позитив", "хочу радіти", "смішний фільм з друзями",
        "щось життєрадісне", "комедія щоб відволіктися від проблем", "фільм для гарного настрою",
        "something funny to cheer me up", "feel good movie", "i want to laugh",
        "веселе кіно для всієї компанії", "хочу заряд позитиву",
    ],
    "relax": [
        "хочу розслабитися", "щось спокійне після роботи", "я втомився, хочу відпочити",
        "легке кіно без напруги", "затишний фільм на вечір", "щось лагідне під плед",
        "спокійний фільм перед сном", "без стресу і жахів", "розмірене неспішне кіно",
        "хочу просто відпочити головою", "м'який добрий фільм", "щось умиротворене",
        "затишна атмосфера", "фільм щоб заспокоїтися", "відпочити після важкого тижня",
        "something cozy and calm", "relaxing movie for the evening", "chill and easy watch",
        "ненав'язливе кіно на фоні", "тихий фільм під чай",
    ],
    "thrill": [
        "хочу адреналіну", "щось напружене", "гострі відчуття", "динамічний бойовик",
        "трилер щоб тримав у напрузі", "погоні та перестрілки", "хочу щоб серце калатало",
        "напружений сюжет з інтригою", "страшний фільм жахів", "хочу полоскотати нерви",
        "екшн з вибухами", "детектив з несподіваною розв'язкою", "щось моторошне",
        "кримінальний трилер", "щось захопливе і швидке", "suspense thriller",
        "i want action and adrenaline", "scary horror movie", "хочу злякатися", "жорсткий бойовик",
    ],
    "inspire": [
        "хочу надихнутися", "мотивуючий фільм", "історія успіху", "фільм про силу волі",
        "щось що надихне змінити життя", "реальна історія подолання труднощів", "кіно про мрію",
        "хочу мотивації", "фільм про спорт і перемогу", "про людину яка не здалася",
        "надихаюча біографія", "фільм після якого хочеться діяти", "про сміливість і віру в себе",
        "inspiring true story", "motivational movie", "хочу повірити в себе",
        "фільм про досягнення мети", "історія тріумфу", "щоб захотілося творити", "про геніїв і відкриття",
    ],
    "romance": [
        "романтичний вечір", "фільм для побачення", "щось про кохання", "дивимося удвох з дівчиною",
        "романтична комедія", "красива історія кохання", "мелодрама на вечір", "фільм про почуття",
        "хочу щось ніжне", "кіно для закоханих", "романтика", "дивимося з хлопцем",
        "щось про стосунки", "romantic movie for date night", "love story",
        "на день святого валентина", "зворушлива історія двох людей", "про перше кохання",
        "фільм для пари", "ніжний романтичний фільм",
    ],
    "catharsis": [
        "хочу поплакати", "щось сумне", "глибока драма", "фільм що зачепить за живе",
        "емоційне кіно", "хочу прожити сильні емоції", "сумний фільм про втрату", "трагічна історія",
        "фільм після якого довго думаєш і плачеш", "зворушлива драма", "щось важке емоційно",
        "драма про життя і смерть", "sad movie to cry", "emotional drama",
        "хочу виплакатися", "щемлива історія", "фільм про горе і втрату", "болюча життєва драма",
        "щось меланхолійне", "сумне але красиве кіно",
    ],
    "escape": [
        "хочу втекти від реальності", "фентезі з магією", "щось про інші світи", "космічна пригода",
        "епічна пригода", "казковий фільм", "фантастика про космос", "хочу поринути в інший світ",
        "магія і чарівники", "фантастичні істоти", "епічна сага", "fantasy adventure",
        "space opera", "щось казкове і чарівне", "пригоди в невідомих землях", "фільм про драконів",
        "науково фантастичний блокбастер", "подорож у часі", "відволіктися від буденності",
        "мультфільм про чарівний світ",
    ],
    "think": [
        "щось щоб подумати", "інтелектуальне кіно", "філософський фільм", "фільм з глибоким змістом",
        "кіно що змушує замислитися", "складний сюжет", "розумний фільм", "фільм з відкритим фіналом",
        "психологічна драма", "кіно про сенс життя", "заплутаний сюжет", "артхаус",
        "thought provoking movie", "mind bending film", "фільм над яким треба думати",
        "про суспільство і мораль", "фільм головоломка", "щось нестандартне і глибоке",
        "антиутопія", "фільм що ламає мозок",
    ],
}

GENRE_LEXICON: dict[int, list[str]] = {
    35: ["комеді", "comedy", "смішн", "кумедн"],
    27: ["жах", "horror", "хоррор", "страшн"],
    53: ["трилер", "thriller"],
    878: ["фантастик", "sci-fi", "scifi", "науково", "космі", "космо", "space"],
    16: ["мульт", "анімац", "animation", "cartoon"],
    10749: ["мелодрам", "романт", "romance", "romantic", "кохан"],
    28: ["бойовик", "екшн", "action"],
    9648: ["детектив", "mystery", "загадк"],
    18: ["драм", "drama"],
    14: ["фентез", "fantasy", "магі", "чарів"],
    12: ["пригод", "adventure"],
    99: ["документ", "documentary"],
    10751: ["сімейн", "family", "дитяч"],
    36: ["історичн", "history", "historical"],
    10752: ["воєн", "війн", "war"],
    37: ["вестерн", "western", "ковбо"],
    10402: ["мюзикл", "музик", "musical", "music"],
    80: ["кримінал", "crime", "мафі", "гангстер"],
}


def detect_genres(text: str) -> list[int]:
    t = text.lower()
    return [gid for gid, stems in GENRE_LEXICON.items() if any(re.search(rf"\b{s}", t) for s in stems)]


def _dataset() -> tuple[list[str], list[str]]:
    X, y = [], []
    for ctx, phrases in SEED_PHRASES.items():
        X.extend(phrases)
        y.extend([ctx] * len(phrases))
    return X, y


class ContextClassifier:
    def __init__(self, encoder=None, temperature: float = 0.05):
        self.encoder = encoder
        self.temperature = temperature
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=1)
        self.model = SoftmaxRegression(l2=0.3)
        self.classes_: list[str] = []
        self._centroids: np.ndarray | None = None

    def fit(self, texts: list[str] | None = None, labels: list[str] | None = None) -> "ContextClassifier":
        if texts is None:
            texts, labels = _dataset()
        X = self.vectorizer.fit_transform(texts)
        self.model.fit(X, labels)
        self.classes_ = list(self.model.classes_)
        if self.encoder is not None:
            E = self.encoder.encode(texts)
            lab = np.asarray(labels)
            C = np.vstack([E[lab == c].mean(0) for c in self.classes_])
            self._centroids = C / np.linalg.norm(C, axis=1, keepdims=True)
        return self

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        p = self.model.predict_proba(self.vectorizer.transform(texts))
        if self.encoder is not None and self._centroids is not None:
            sims = self.encoder.encode(texts) @ self._centroids.T / self.temperature
            sims -= sims.max(1, keepdims=True)
            ps = np.exp(sims)
            ps /= ps.sum(1, keepdims=True)
            p = (p + ps) / 2
        return p

    def predict(self, text: str, genre_boost: float = 2.0) -> dict:
        """Прогноз з уточненням за явно згаданими жанрами:

        P(c | q) ∝ P_model(c | q) · (1 + η · E(prior(жанри), c))
        """
        p = self.predict_proba([text])[0]
        hints = detect_genres(text)
        if hints:
            prior = genre_prior(hints)
            boost = np.array([context_match(prior, CONTEXT_BY_CODE[c]) for c in self.classes_])
            p = p * (1 + genre_boost * boost)
            p = p / p.sum()
        order = np.argsort(-p)
        return {
            "context": self.classes_[order[0]],
            "confidence": float(p[order[0]]),
            "distribution": {self.classes_[i]: round(float(p[i]), 4) for i in order},
            "genre_hints": hints,
        }


def cross_validate(encoder=None, k: int = 5) -> dict:
    """k-кратна стратифікована крос-валідація: точність і матриця помилок."""
    texts, labels = _dataset()
    texts_a, labels_a = np.array(texts, dtype=object), np.array(labels)
    classes = sorted(set(labels))
    conf = np.zeros((len(classes), len(classes)), dtype=int)
    accs = []
    for tr, te in stratified_kfold(labels_a, k=k):
        clf = ContextClassifier(encoder=encoder).fit(list(texts_a[tr]), list(labels_a[tr]))
        pred = [clf.classes_[i] for i in clf.predict_proba(list(texts_a[te])).argmax(1)]
        accs.append(np.mean([p == t for p, t in zip(pred, labels_a[te])]))
        for p, t in zip(pred, labels_a[te]):
            conf[classes.index(t), classes.index(p)] += 1
    return {"accuracy_mean": float(np.mean(accs)), "accuracy_std": float(np.std(accs)),
            "classes": classes, "confusion": conf.tolist(), "n_samples": len(texts)}

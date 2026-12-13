"""Сценарії TEST-01…TEST-05 з технічного завдання — на навченому рушії."""
import pytest

from tests.conftest import needs_data

pytestmark = needs_data


@pytest.fixture(scope="module")
def engine(client):  # client запускає lifespan → рушій побудовано
    from app.services.engine import engine
    return engine


@pytest.fixture(scope="module")
def warm_user(engine):
    from app.services.engine import UserSignals
    s = engine.state
    ids = [int(m) for m in s.movie_ids[:30]]
    return UserSignals(user_id=-1, rated_ids=ids, ratings=[5.0, 4.0, 3.0] * 10)


def test_01_hidden_movies_are_excluded(engine, warm_user):
    first = engine.recommend(warm_user, limit=10)["items"]
    hidden = {m["id"] for m in first[:5]}
    warm_user.hidden_ids = hidden
    try:
        again = engine.recommend(warm_user, limit=10)["items"]
    finally:
        warm_user.hidden_ids = set()
    assert not hidden & {m["id"] for m in again}


def test_rated_movies_are_never_recommended(engine, warm_user):
    out = engine.recommend(warm_user, limit=50)["items"]
    assert not set(warm_user.rated_ids) & {m["id"] for m in out}


@pytest.mark.parametrize("k", [1, 5, 12, 40])
def test_02_result_respects_limit(engine, warm_user, k):
    assert len(engine.recommend(warm_user, limit=k)["items"]) == k


@pytest.mark.parametrize("k", [0, -3])
def test_03_non_positive_limit_raises(engine, warm_user, k):
    with pytest.raises(ValueError):
        engine.recommend(warm_user, limit=k)


def test_04_scores_sorted_without_diversification(engine, warm_user):
    items = engine.recommend(warm_user, limit=20, diversity=0.0)["items"]
    scores = [m["score"] for m in items]
    assert scores == sorted(scores, reverse=True)
    assert [m["rank"] for m in items] == list(range(1, 21))


def test_05_cold_user_without_cf_signal(engine):
    from app.services.engine import UserSignals
    out = engine.recommend(UserSignals(user_id=-2), limit=10, context="relax")
    assert len(out["items"]) == 10
    assert out["weights"]["beta"] == 0
    assert sum(out["weights"].values()) == pytest.approx(1.0, abs=1e-3)


def test_watchlist_changes_collaborative_scores(engine):
    from app.services.engine import UserSignals
    ids = [int(m) for m in engine.state.movie_ids[:14]]
    base = {"user_id": -3, "rated_ids": ids[:10], "ratings": [4.0, 5.0] * 5}
    plain, with_list = (engine.recommend(UserSignals(**base, watchlist_ids=w), limit=20)["items"]
                        for w in (set(), set(ids[10:])))
    cf = [{m["id"]: m["components"]["collaborative"] for m in items} for items in (plain, with_list)]
    common = cf[0].keys() & cf[1].keys()
    assert common and any(abs(cf[0][m] - cf[1][m]) > 1e-3 for m in common)


def test_explanations_are_complete(engine, warm_user):
    for m in engine.recommend(warm_user, limit=5, context="thrill")["items"]:
        e = m["explanation"]
        assert e["summary"] and e["reasons"]
        assert set(e["contributions"]) == {"content", "collaborative", "emotion", "quality"}
        assert e["dominant_factor"] in e["contributions"]


def test_context_changes_recommendations(engine, warm_user):
    a = {m["id"] for m in engine.recommend(warm_user, limit=12, context="uplifting")["items"]}
    b = {m["id"] for m in engine.recommend(warm_user, limit=12, context="catharsis")["items"]}
    assert a != b

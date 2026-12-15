"""Premium-функції: «Разом» (FR-23), «Відкриття» (FR-24) та пробний період (FR-25)."""
import numpy as np
import pytest

from app.api.together import normalize_code
from app.services import billing
from tests.conftest import API, needs_data

pytestmark = needs_data


@pytest.fixture(scope="module")
def engine(client):
    from app.services.engine import engine
    return engine


def _signals(engine, offset: int, liked: float):
    from app.services.engine import UserSignals
    ids = [int(m) for m in engine.state.movie_ids[offset:offset + 20]]
    return UserSignals(user_id=-1 - offset, rated_ids=ids, ratings=[liked, 4.0] * 10)


# ---------------------------------------------------------------- рушій

def test_group_excludes_what_any_member_has_seen(engine):
    a, b = _signals(engine, 0, 5.0), _signals(engine, 200, 3.0)
    b.hidden_ids = {int(engine.state.movie_ids[500])}
    out = engine.recommend_group([("Ви", a), ("Оля", b)], limit=15)
    seen = set(a.rated_ids) | set(b.rated_ids) | b.hidden_ids
    assert len(out["items"]) == 15 and not seen & {i["id"] for i in out["items"]}
    assert out["strategy"]["members"] == 2
    for item in out["items"]:
        assert [m["name"] for m in item["members"]] == ["Ви", "Оля"]
        assert all(0 <= m["fit"] <= 1 and m["position"] >= 1 for m in item["members"])


def test_group_aggregation_protects_the_least_satisfied(engine):
    """Кожен обраний фільм підходить кожному учасникові краще, ніж більшість каталогу."""
    a, b = _signals(engine, 0, 5.0), _signals(engine, 300, 5.0)
    out = engine.recommend_group([("A", a), ("B", b)], limit=10)
    assert min(m["fit"] for i in out["items"] for m in i["members"]) > 0.5


def test_group_with_context_and_validation(engine):
    a = _signals(engine, 0, 5.0)
    out = engine.recommend_group([("Ви", a)], context="relax", limit=5)
    assert out["applied_context"] == "relax"
    with pytest.raises(ValueError):
        engine.recommend_group([])


def test_discovery_prefers_lesser_known_films(engine):
    sig = _signals(engine, 0, 5.0)
    s = engine.state
    threshold = np.quantile(s.count[s.count > 0], 0.75)
    usual = engine.recommend(sig, limit=12)["items"]
    found = engine.recommend(sig, limit=12, discovery=True)
    assert found["meta"]["discovery"] is True
    assert all(i["rating_count"] <= threshold for i in found["items"])
    assert np.median([i["rating_count"] for i in found["items"]]) < np.median([i["rating_count"] for i in usual])


def test_code_normalization():
    assert normalize_code(" abcd-ef23 ") == "ABCDEF23"


# ---------------------------------------------------------------- API

def test_taste_code_lifecycle(client, new_user):
    _, headers = new_user
    assert client.get(f"{API}/me/taste-code", headers=headers).json()["code"] is None
    first = client.post(f"{API}/me/taste-code", headers=headers).json()["code"]
    second = client.post(f"{API}/me/taste-code", headers=headers).json()["code"]
    assert first != second and len(second) == 9 and second[4] == "-"
    assert client.get(f"{API}/me/taste-code", headers=headers).json()["code"] == second
    assert client.delete(f"{API}/me/taste-code", headers=headers).status_code == 204
    assert client.get(f"{API}/me/taste-code", headers=headers).json()["code"] is None


def test_together_needs_premium_and_valid_codes(client, new_user, demo_headers):
    _, headers = new_user
    code = client.post(f"{API}/me/taste-code", headers=demo_headers).json()["code"]
    assert client.get(f"{API}/together/members/{code.lower()}", headers=headers).json()["display_name"]
    assert client.get(f"{API}/together/members/ZZZZ-ZZZZ", headers=headers).status_code == 404
    assert client.get(f"{API}/together/members/{code}", headers=demo_headers).status_code == 422  # власний код

    body = {"codes": [code], "context": "uplifting", "limit": 6}
    assert client.post(f"{API}/together/recommendations", json=body, headers=headers).status_code == 402
    assert client.post(f"{API}/me/subscription/trial", headers=headers).status_code == 201

    r = client.post(f"{API}/together/recommendations", json=body, headers=headers)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 6 and len(items[0]["members"]) == 2 and items[0]["members"][0]["name"] == "Ви"
    bad = {**body, "context": "nope"}
    assert client.post(f"{API}/together/recommendations", json=bad, headers=headers).status_code == 422
    too_many = {"codes": [code] * (billing.GROUP_MAX_FRIENDS + 1)}
    assert client.post(f"{API}/together/recommendations", json=too_many, headers=headers).status_code == 422

    # після зміни коду старий більше не діє
    client.post(f"{API}/me/taste-code", headers=demo_headers)
    assert client.post(f"{API}/together/recommendations", json=body, headers=headers).status_code == 404


def test_trial_once_then_paid_extends_it(client, new_user):
    _, headers = new_user
    assert client.get(f"{API}/recommendations", params={"discovery": True}, headers=headers).status_code == 402
    state = client.get(f"{API}/me/subscription", headers=headers).json()
    assert state["trial_available"] is True

    assert client.post(f"{API}/me/subscription/trial", headers=headers).status_code == 201
    state = client.get(f"{API}/me/subscription", headers=headers).json()
    assert state["entitlements"]["group_watch"] and state["subscription"]["trial"] is True
    assert state["subscription"]["plan_name"] == billing.TRIAL.name and state["trial_available"] is False
    assert client.post(f"{API}/me/subscription/trial", headers=headers).status_code == 400
    assert client.get(f"{API}/recommendations", params={"discovery": True}, headers=headers).status_code == 200

    trial_end = state["subscription"]["current_period_end"]
    pid = client.post(f"{API}/me/subscription/checkout", json={"plan_code": "premium_month"},
                      headers=headers).json()["payment"]["id"]
    client.post(f"{API}/me/payments/{pid}/sandbox-confirm", headers=headers)
    sub = client.get(f"{API}/me/subscription", headers=headers).json()["subscription"]
    assert sub["trial"] is False and sub["current_period_end"] > trial_end  # оплачений місяць іде після пробного


def test_admin_sees_trials_and_group_sessions(client, admin_headers):
    data = client.get(f"{API}/admin/overview", headers=admin_headers).json()
    assert data["revenue"]["active_trials"] >= 1 and data["group_sessions_30d"] >= 1
    assert client.post(f"{API}/me/subscription/trial", headers=admin_headers).status_code == 400


def test_match_stays_within_100_percent_with_mood_text(client, demo_headers):
    """Підсилення жанрів-підказок впливає на порядок, але не на відсоток збігу."""
    r = client.get(f"{API}/recommendations", params={"query": "хочу щось смішне й легке комедію", "limit": 30,
                                                     "log": False}, headers=demo_headers)
    assert r.status_code == 200
    items = r.json()["items"]
    assert all(0 <= i["match"] <= 1 for i in items)
    assert any(i["score"] > i["match"] for i in items)  # підсилення справді спрацювало

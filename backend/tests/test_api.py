"""Інтеграційні тести REST API (тимчасова копія БД)."""
import uuid

from tests.conftest import API, needs_data

pytestmark = needs_data


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_register_login_and_me(client):
    email, pw = f"t{uuid.uuid4().hex[:8]}@example.com", "tykhyi-vechir-u-kino"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": pw, "display_name": "Тест"})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["onboarding_completed"] is False
    dup = client.post(f"{API}/auth/register", json={"email": email, "password": pw, "display_name": "Т"})
    assert dup.status_code == 409
    tok = client.post(f"{API}/auth/login", json={"email": email, "password": pw}).json()["access_token"]
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["email"] == email


def test_auth_errors(client):
    assert client.post(f"{API}/auth/login", json={"email": "demo@rakurs.app", "password": "wrong"}).status_code == 401
    assert client.get(f"{API}/me/analytics").status_code == 401
    assert client.get(f"{API}/recommendations", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_catalog_and_movie(client):
    tax = client.get(f"{API}/taxonomy").json()
    assert len(tax["emotions"]) == 9 and len(tax["contexts"]) == 8
    page = client.get(f"{API}/movies", params={"size": 5, "sort": "rating"}).json()
    assert len(page["items"]) == 5 and page["total"] > 1000
    mid = page["items"][0]["id"]
    m = client.get(f"{API}/movies/{mid}").json()
    assert len(m["emotions"]) == 9 and len(m["rating_histogram"]) == 10
    assert client.get(f"{API}/movies/{mid}/similar", params={"k": 6}).status_code == 200
    assert client.get(f"{API}/movies/999999999").status_code == 404


def test_recommendations_flow(client, demo_headers):
    r = client.get(f"{API}/recommendations", params={"limit": 8, "context": "relax"}, headers=demo_headers)
    assert r.status_code == 200
    body = r.json()
    assert len(body["items"]) == 8 and body["applied_context"] == "relax"
    assert body["recommendation_id"] is not None
    assert client.get(f"{API}/recommendations", params={"limit": 0}, headers=demo_headers).status_code == 422
    q = client.get(f"{API}/recommendations", params={"query": "хочу поплакати", "limit": 4},
                   headers=demo_headers).json()
    assert q["detection"]["context"] == "catharsis"


def test_rating_watchlist_hidden_cycle(client, demo_headers):
    page = client.get(f"{API}/movies", params={"size": 40, "sort": "year"}).json()["items"]
    mid = page[-1]["id"]
    for value, code in ((4.5, 200), (2.0, 200), (4.5, 200), (7, 422), (0, 422), (3.3, 422)):
        r = client.post(f"{API}/ratings", json={"movie_id": mid, "rating_value": value}, headers=demo_headers)
        assert r.status_code == code
    state = client.get(f"{API}/movies/{mid}", headers=demo_headers).json()["user_state"]
    assert state["rating"] == 4.5
    assert client.delete(f"{API}/ratings/{mid}", headers=demo_headers).status_code in (200, 204)

    assert client.put(f"{API}/me/watchlist/{mid}", headers=demo_headers).status_code in (200, 204)
    assert mid in [m["id"] for m in client.get(f"{API}/me/watchlist", headers=demo_headers).json()]
    client.delete(f"{API}/me/watchlist/{mid}", headers=demo_headers)

    client.put(f"{API}/me/hidden/{mid}", headers=demo_headers)
    recs = client.get(f"{API}/recommendations", params={"limit": 12, "log": False}, headers=demo_headers).json()
    assert mid not in [m["id"] for m in recs["items"]]
    client.delete(f"{API}/me/hidden/{mid}", headers=demo_headers)


def test_events_and_context_detection(client, demo_headers):
    assert client.post(f"{API}/events", json={"event_type": "view", "movie_id": 1, "value": 30},
                       headers=demo_headers).status_code == 202
    assert client.post(f"{API}/events", json={"event_type": "hack"}, headers=demo_headers).status_code == 422
    d = client.post(f"{API}/emotion-context", json={"text_query": "романтичний вечір удвох"}).json()
    assert d["detected_context"] == "romance"


def test_analytics_and_lab(client, demo_headers):
    a = client.get(f"{API}/me/analytics", headers=demo_headers).json()
    for key in ("summary", "rating_style", "genres", "emotions", "diversity", "persona", "model", "activity",
                "insights"):
        assert key in a
    assert len(a["activity"]["matrix"]) == 7 and len(a["activity"]["matrix"][0]) == 24
    assert client.get(f"{API}/me/taste-map", headers=demo_headers).json()["points"]
    assert "e1_methods" in client.get(f"{API}/lab/evaluation").json()
    assert set(client.get(f"{API}/lab/load-test").json()["scenarios"]) == {"load", "stress", "spike"}
    assert client.get(f"{API}/lab/model").json()["items"] > 1000
    assert client.get(f"{API}/lab/online").json()["sessions"] >= 1


def test_catalog_filters(client):
    def items(**params):
        return client.get(f"{API}/movies", params={"size": 100, **params}).json()["items"]
    assert all(1990 <= m["year"] <= 1995 for m in items(year_from=1990, year_to=1995))
    assert all("Комедія" in m["genres"] for m in items(genre=35))
    scary, everything = items(emotion="fear"), client.get(f"{API}/movies").json()["total"]
    assert scary and len(scary) < everything
    assert client.get(f"{API}/movies/999999999/similar").status_code == 404


def test_onboarding_flow(client, new_user):
    _, headers = new_user
    movies = client.get(f"{API}/onboarding/movies").json()
    assert len(movies) == 30
    assert client.put(f"{API}/me/preferences", json={"genre_ids": [35, 35, 18, 999999]},
                      headers=headers).status_code == 200
    assert sorted(client.get(f"{API}/me/preferences", headers=headers).json()["genre_ids"]) == [18, 35]
    for m in movies[:5]:
        client.post(f"{API}/ratings", json={"movie_id": m["id"], "rating_value": 4}, headers=headers)
    client.post(f"{API}/me/onboarding/complete", headers=headers)
    assert client.get(f"{API}/auth/me", headers=headers).json()["onboarding_completed"] is True
    assert len(client.get(f"{API}/me/ratings", headers=headers).json()) == 5
    recs = client.get(f"{API}/recommendations", headers=headers).json()
    assert recs["weights"]["beta"] > 0 and not {m["id"] for m in movies[:5]} & {m["id"] for m in recs["items"]}


def test_unknown_movie_is_rejected(client, demo_headers):
    body = {"movie_id": 999999999, "rating_value": 4}
    assert client.post(f"{API}/ratings", json=body, headers=demo_headers).status_code == 404
    assert client.put(f"{API}/me/watchlist/999999999", headers=demo_headers).status_code == 404
    event = {"event_type": "view", "movie_id": 999999999}
    assert client.post(f"{API}/events", json=event, headers=demo_headers).status_code == 404


def test_concurrent_rating_is_saved_once(client, new_user, monkeypatch):
    """Гонка запитів: перша спроба збереження натрапляє на порушення унікальності й повторюється."""
    from sqlalchemy.exc import IntegrityError

    from app.api import interactions
    original, calls = interactions._save_rating, []

    def flaky(*args):
        calls.append(1)
        if len(calls) == 1:
            raise IntegrityError("INSERT", {}, Exception("UNIQUE"))
        return original(*args)
    monkeypatch.setattr(interactions, "_save_rating", flaky)
    _, headers = new_user
    r = client.post(f"{API}/ratings", json={"movie_id": 1, "rating_value": 5}, headers=headers)
    assert r.status_code == 200 and len(calls) == 2
    assert len(client.get(f"{API}/me/ratings", headers=headers).json()) == 1


def test_hidden_list(client, new_user):
    _, headers = new_user
    client.put(f"{API}/me/hidden/1", headers=headers)
    assert [m["id"] for m in client.get(f"{API}/me/hidden", headers=headers).json()] == [1]

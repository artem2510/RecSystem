"""Рольова модель доступу (RBAC) та панель адміністратора."""
import pytest

from app.models import ROLE_ADMIN
from tests.conftest import ADMIN_EMAIL, API, PASSWORD, needs_data

pytestmark = needs_data

ADMIN_ROUTES = [("GET", "/admin/overview"), ("GET", "/admin/users"), ("PATCH", "/admin/users/1000"),
                ("GET", "/admin/movies"), ("PATCH", "/admin/movies/1"), ("POST", "/admin/model/retrain"),
                ("GET", "/admin/audit")]


@pytest.mark.parametrize("method, path", ADMIN_ROUTES)
def test_admin_routes_require_admin_role(client, demo_headers, method, path):
    body = {} if method == "PATCH" else None
    assert client.request(method, API + path, json=body).status_code == 401
    assert client.request(method, API + path, json=body, headers=demo_headers).status_code == 403


def test_role_cannot_be_set_on_registration(client):
    r = client.post(f"{API}/auth/register", json={"email": "mass@example.com", "password": PASSWORD,
                                                  "display_name": "M", "role": ROLE_ADMIN})
    assert r.json()["user"]["role"] == "user"


def test_overview(client, admin_headers):
    o = client.get(f"{API}/admin/overview", headers=admin_headers).json()
    assert o["users"]["total"] >= 2 and o["catalog"]["total"] > 1000
    assert o["revenue"]["sandbox"] is True and o["model"]["ratings"] > 10_000


def test_block_and_promote_user(client, admin_headers, new_user):
    user, headers = new_user
    found = client.get(f"{API}/admin/users", params={"q": user["email"]}, headers=admin_headers).json()
    assert found["total"] == 1 and found["items"][0]["id"] == user["id"]

    path = f"{API}/admin/users/{user['id']}"
    assert client.patch(path, json={"is_active": False}, headers=admin_headers).status_code == 200
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401  # чинний токен більше не діє
    login = client.post(f"{API}/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert login.status_code == 403

    client.patch(path, json={"is_active": True, "role": "admin"}, headers=admin_headers)
    assert client.get(f"{API}/admin/overview", headers=headers).status_code == 200
    assert client.patch(path, json={"role": "root"}, headers=admin_headers).status_code == 422
    log = client.get(f"{API}/admin/audit", headers=admin_headers).json()
    assert log[0]["action"] == "user.update" and log[0]["target"] == f"user:{user['id']}"


def test_admin_cannot_change_self_or_community(client, admin_headers):
    me = client.get(f"{API}/auth/me", headers=admin_headers).json()
    assert me["email"] == ADMIN_EMAIL
    r = client.patch(f"{API}/admin/users/{me['id']}", json={"role": "user"}, headers=admin_headers)
    assert r.status_code == 409
    assert client.patch(f"{API}/admin/users/1", json={"is_active": False}, headers=admin_headers).status_code == 404
    delete = client.post(f"{API}/auth/me/delete", json={"password": "wrong"}, headers=admin_headers)
    assert delete.status_code == 403


def test_unpublished_movie_disappears_everywhere(client, admin_headers, new_user):
    _, headers = new_user
    recs = client.get(f"{API}/recommendations", params={"limit": 5}, headers=headers).json()["items"]
    movie = recs[0]
    path = f"{API}/admin/movies/{movie['id']}"
    assert client.patch(path, json={"is_published": False}, headers=admin_headers).status_code == 200
    try:
        again = client.get(f"{API}/recommendations", params={"limit": 12}, headers=headers).json()["items"]
        assert movie["id"] not in {m["id"] for m in again}
        assert client.get(f"{API}/movies/{movie['id']}", headers=headers).status_code == 404
        assert client.get(f"{API}/movies/{movie['id']}", headers=admin_headers).status_code == 200
        catalog = client.get(f"{API}/movies", params={"q": movie["title"], "size": 100}).json()["items"]
        assert movie["id"] not in {m["id"] for m in catalog}
        hidden = client.get(f"{API}/admin/movies", params={"only_unpublished": True}, headers=admin_headers).json()
        assert movie["id"] in {m["id"] for m in hidden["items"]}
    finally:
        client.patch(path, json={"is_published": True}, headers=admin_headers)
    assert client.get(f"{API}/movies/{movie['id']}").status_code == 200


def test_edit_title_is_visible_without_retraining(client, admin_headers):
    before = client.get(f"{API}/movies/1").json()["title"]
    client.patch(f"{API}/admin/movies/1", json={"title": "Нова назва"}, headers=admin_headers)
    assert client.get(f"{API}/movies/1").json()["title"] == "Нова назва"
    client.patch(f"{API}/admin/movies/1", json={"title": before}, headers=admin_headers)
    assert client.patch(f"{API}/admin/movies/999999", json={}, headers=admin_headers).status_code == 404


def test_retrain_replaces_model_state(client, admin_headers):
    from app.services.engine import engine
    old = engine.state
    assert client.post(f"{API}/admin/model/retrain", headers=admin_headers).status_code == 202
    assert engine.state is not old and engine.state.n_ratings > 0

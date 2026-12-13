"""FR-22: «Де подивитися» — сервіс із підставним джерелом даних, без звернень до мережі."""
import pytest

from app.services import watch
from app.services.watch import WatchProviders, WatchUnavailable
from tests.conftest import API, needs_data

APPLE = {"provider_id": 2, "provider_name": "Apple TV Store", "logo_path": "/apple.png", "display_priority": 3}
NETFLIX = {"provider_id": 8, "provider_name": "Netflix", "logo_path": "/netflix.png", "display_priority": 1}
MEGOGO = {"provider_id": 539, "provider_name": "Megogo", "logo_path": "/megogo.png", "display_priority": 2}
SAMPLE = {
    "UA": {"link": "https://www.themoviedb.org/movie/603/watch?locale=UA",
           "rent": [APPLE], "flatrate": [MEGOGO, NETFLIX], "buy": [APPLE]},
    "PL": {"link": "https://www.themoviedb.org/movie/603/watch?locale=PL", "buy": [APPLE]},
    "RU": {"link": "https://www.themoviedb.org/movie/603/watch?locale=RU", "buy": [APPLE]},
    "XX": {"link": "https://www.themoviedb.org/movie/603/watch?locale=XX"},
}


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Source:
    """Підставне джерело: рахує звернення й може імітувати збій."""

    def __init__(self, data=SAMPLE):
        self.data, self.calls, self.fail = data, 0, False

    def __call__(self, tmdb_id):
        self.calls += 1
        if self.fail:
            raise WatchUnavailable("немає зв'язку")
        return self.data


def test_groups_are_ordered_by_type_and_priority():
    out = WatchProviders(Source()).for_movie(603, "ua")
    assert out["status"] == "ok" and out["region"] == "UA"
    assert out["link"] == SAMPLE["UA"]["link"]
    assert [g["type"] for g in out["groups"]] == ["flatrate", "rent", "buy"]
    assert [p["name"] for p in out["groups"][0]["providers"]] == ["Netflix", "Megogo"]
    assert out["groups"][0]["providers"][0] == {"id": 8, "name": "Netflix", "logo_path": "/netflix.png"}


def test_regions_list_only_countries_with_offers_and_excludes_ru_by():
    w = WatchProviders(Source())
    assert w.for_movie(603)["regions"] == ["PL", "UA"]
    assert w.for_movie(603, "RU")["status"] == "none"


def test_region_without_offers():
    out = WatchProviders(Source()).for_movie(603, "DE")
    assert out == {"status": "none", "region": "DE", "regions": ["PL", "UA"], "link": None, "groups": []}


def test_one_request_serves_all_regions_until_ttl_expires():
    src, clock = Source(), Clock()
    w = WatchProviders(src, ttl=100, clock=clock)
    w.for_movie(603, "UA")
    w.for_movie(603, "PL")
    assert src.calls == 1
    clock.t = 101
    w.for_movie(603, "UA")
    assert src.calls == 2


def test_failure_is_reported_and_retried_after_short_ttl():
    src, clock = Source(), Clock()
    src.fail = True
    w = WatchProviders(src, ttl=1000, error_ttl=10, clock=clock)
    assert w.for_movie(603)["status"] == "unavailable"
    assert w.for_movie(603)["status"] == "unavailable" and src.calls == 1  # збій не повторюється на кожен запит
    src.fail, clock.t = False, 11
    assert w.for_movie(603)["status"] == "ok" and src.calls == 2


def test_cache_is_bounded():
    src = Source()
    w = WatchProviders(src, max_items=2)
    for tmdb_id in (1, 2, 3):
        w.for_movie(tmdb_id)
    w.for_movie(1)  # витіснено найдавніший запис
    assert src.calls == 4


def test_missing_api_key_means_unavailable(monkeypatch):
    monkeypatch.setattr(watch.settings, "TMDB_API_KEY", "")
    with pytest.raises(WatchUnavailable):
        watch.tmdb_fetcher(603)


def test_network_error_means_unavailable(monkeypatch):
    import httpx

    def broken(*args, **kwargs):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(watch.settings, "TMDB_API_KEY", "test-key")
    monkeypatch.setattr(watch.httpx, "get", broken)
    with pytest.raises(WatchUnavailable):
        watch.tmdb_fetcher(603)


@pytest.fixture
def stub_source(monkeypatch):
    src = Source()
    monkeypatch.setattr(watch.watch_providers, "fetcher", src)
    watch.watch_providers.clear()
    yield src
    watch.watch_providers.clear()


@needs_data
def test_watch_endpoint(client, stub_source):
    movie_id = client.get(f"{API}/movies", params={"size": 1}).json()["items"][0]["id"]
    r = client.get(f"{API}/movies/{movie_id}/watch", params={"region": "UA"})
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert client.get(f"{API}/movies/{movie_id}/watch", params={"region": "Ukraine"}).status_code == 422
    assert client.get(f"{API}/movies/99999999/watch").status_code == 404


@needs_data
def test_watch_click_is_counted_for_admin(client, new_user, admin_headers, stub_source):
    _, headers = new_user
    before = client.get(f"{API}/admin/overview", headers=admin_headers).json()["watch_clicks_30d"]
    event = {"event_type": "watch_click", "movie_id": 1, "value": 8, "context": "UA"}
    assert client.post(f"{API}/events", json=event, headers=headers).status_code == 202
    assert client.get(f"{API}/admin/overview", headers=admin_headers).json()["watch_clicks_30d"] == before + 1

"""Де подивитися фільм (FR-22): легальні сервіси за країною.

Дані бере з TMDB (``/movie/{id}/watch/providers``), а TMDB — з JustWatch. Умови TMDB вимагають
вказувати JustWatch як джерело, тому клієнт показує це поруч зі списком.

Одна відповідь TMDB містить усі країни, тож у кеші зберігається вона цілком: зміна країни
не потребує нового запиту. Успішна відповідь живе в кеші добу, а помилка — кілька хвилин,
щоб збій TMDB не породжував лавину повторних запитів і водночас швидко минав.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)

TMDB_URL = "https://api.themoviedb.org/3"
# Способи перегляду в порядку показу
OFFER_TYPES = (("flatrate", "Підписка"), ("free", "Безкоштовно"), ("ads", "З рекламою"),
               ("rent", "Оренда"), ("buy", "Купівля"))
DEFAULT_REGION = "UA"
EXCLUDED_REGIONS = {"RU", "BY"}

Fetcher = Callable[[int], dict]


class WatchUnavailable(Exception):
    """Дані про сервіси зараз отримати неможливо."""


def tmdb_fetcher(tmdb_id: int) -> dict:
    """Усі країни для фільму: ``{"UA": {"link": …, "rent": […], …}, …}``."""
    if not settings.TMDB_API_KEY:
        raise WatchUnavailable("TMDB_API_KEY не задано")
    try:
        r = httpx.get(f"{TMDB_URL}/movie/{tmdb_id}/watch/providers",
                      params={"api_key": settings.TMDB_API_KEY}, timeout=settings.WATCH_TIMEOUT_SECONDS)
        r.raise_for_status()
        return r.json().get("results", {})
    except (httpx.HTTPError, ValueError) as e:
        raise WatchUnavailable(str(e)) from e


class WatchProviders:
    def __init__(self, fetcher: Fetcher = tmdb_fetcher, ttl: float = 24 * 3600, error_ttl: float = 300,
                 max_items: int = 5000, clock: Callable[[], float] = time.monotonic):
        self.fetcher, self.ttl, self.error_ttl, self.max_items = fetcher, ttl, error_ttl, max_items
        self._clock = clock
        self._cache: OrderedDict[int, tuple[float, dict | None]] = OrderedDict()
        self._lock = threading.Lock()

    def _regions(self, tmdb_id: int) -> dict | None:
        """Дані всіх країн або ``None``, якщо джерело недоступне."""
        now = self._clock()
        with self._lock:
            hit = self._cache.get(tmdb_id)
            if hit and hit[0] > now:
                self._cache.move_to_end(tmdb_id)
                return hit[1]
        try:
            data, expires = self.fetcher(tmdb_id), now + self.ttl
        except WatchUnavailable as e:
            log.warning("Сервіси перегляду для TMDB %s недоступні: %s", tmdb_id, e)
            data, expires = None, now + self.error_ttl
        with self._lock:
            self._cache[tmdb_id] = (expires, data)
            self._cache.move_to_end(tmdb_id)
            while len(self._cache) > self.max_items:
                self._cache.popitem(last=False)
        return data

    def for_movie(self, tmdb_id: int, region: str = DEFAULT_REGION) -> dict:
        region = region.upper()
        data = self._regions(tmdb_id)
        if data is None:
            return {"status": "unavailable", "region": region, "regions": [], "link": None, "groups": []}
        regions = sorted(r for r, v in data.items() if r not in EXCLUDED_REGIONS and _has_offers(v))
        offers = data.get(region) if region not in EXCLUDED_REGIONS else None
        groups = []
        for key, label in OFFER_TYPES:
            items = sorted((offers or {}).get(key) or [], key=lambda p: p.get("display_priority", 999))
            if items:
                groups.append({"type": key, "label": label, "providers": [
                    {"id": p["provider_id"], "name": p["provider_name"], "logo_path": p.get("logo_path")}
                    for p in items]})
        return {"status": "ok" if groups else "none", "region": region, "regions": regions,
                "link": (offers or {}).get("link") if groups else None, "groups": groups}

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()


def _has_offers(region_data: dict) -> bool:
    return any(region_data.get(key) for key, _ in OFFER_TYPES)


watch_providers = WatchProviders()

"""Redis-backed read-through cache for weather forecasts.

The cache is a decorator around the `WeatherProvider` port, so routers and the
agent keep working with the same interface. Cache failures degrade to an
uncached upstream call: Redis is an optimisation, never a dependency.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

from redis.asyncio import Redis

from .providers import WeatherProvider
from .schemas import Period, WeatherResponse

logger = logging.getLogger(__name__)

CACHE_KEY_PREFIX = "weather:v1"


class Cache(Protocol):
    """Minimal cache surface used by `CachingWeatherProvider`."""

    async def get(self, key: str) -> str | None:
        ...

    async def set(self, key: str, value: str, *, ex: int) -> Any:
        ...


class RedisCache:
    """Adapter over a `redis.asyncio` client implementing the `Cache` port."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    @classmethod
    def from_url(cls, url: str, *, timeout_s: float = 1.0) -> "RedisCache":
        return cls(
            Redis.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=timeout_s,
                socket_timeout=timeout_s,
            )
        )

    async def get(self, key: str) -> str | None:
        return await self._client.get(key)

    async def set(self, key: str, value: str, *, ex: int) -> Any:
        return await self._client.set(key, value, ex=ex)

    async def aclose(self) -> None:
        try:
            await self._client.aclose()
        except Exception as exc:  # shutdown must not fail on a dead Redis
            logger.warning("Could not close Redis client: %s", exc)


class CachingWeatherProvider:
    """Read-through cache in front of another `WeatherProvider`."""

    def __init__(
        self, inner: WeatherProvider, cache: Cache, *, ttl_s: int = 900
    ) -> None:
        if ttl_s < 1:
            raise ValueError("ttl_s must be at least 1")
        self._inner = inner
        self._cache = cache
        self._ttl_s = ttl_s

    async def forecast(self, location: str, period: Period) -> WeatherResponse:
        key = cache_key(location, period)

        cached = await self._read(key)
        if cached is not None:
            return cached

        data = await self._inner.forecast(location, period)
        await self._write(key, data)
        return data

    async def _read(self, key: str) -> WeatherResponse | None:
        try:
            raw = await self._cache.get(key)
        except Exception as exc:
            logger.warning("Weather cache read failed (%s); fetching upstream", exc)
            return None

        if raw is None:
            return None
        try:
            return WeatherResponse.model_validate_json(raw)
        except Exception as exc:
            logger.warning("Discarding invalid cached weather for %s: %s", key, exc)
            return None

    async def _write(self, key: str, data: WeatherResponse) -> None:
        try:
            await self._cache.set(key, data.model_dump_json(), ex=self._ttl_s)
        except Exception as exc:
            logger.warning("Weather cache write failed (%s); continuing uncached", exc)


def cache_key(location: str, period: Period) -> str:
    """Normalise the lookup so casing and extra whitespace share an entry."""
    normalised = " ".join(location.split()).casefold()
    return f"{CACHE_KEY_PREFIX}:{period.value}:{normalised}"

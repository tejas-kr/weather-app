"""Read-through cache tests with an in-memory fake (no Redis required)."""

import asyncio

import pytest

from backend.agent.cache import CachingWeatherProvider, cache_key
from backend.agent.providers import WeatherUpstreamError
from backend.agent.schemas import Period
from tests.fakes import sample_weather


class FakeCache:
    def __init__(self):
        self.values = {}
        self.get_error = None
        self.set_error = None
        self.set_calls = []

    async def get(self, key):
        if self.get_error is not None:
            raise self.get_error
        return self.values.get(key)

    async def set(self, key, value, *, ex):
        if self.set_error is not None:
            raise self.set_error
        self.values[key] = value
        self.set_calls.append((key, ex))
        return True


class CountingProvider:
    def __init__(self, data=None, error=None):
        self.data = data or sample_weather()
        self.error = error
        self.calls = []

    async def forecast(self, location, period):
        self.calls.append((location, period))
        if self.error is not None:
            raise self.error
        return self.data


def run(provider, cache, location="Delhi", period=Period.week):
    wrapped = CachingWeatherProvider(provider, cache, ttl_s=60)
    return asyncio.run(wrapped.forecast(location, period))


def test_caches_successful_forecast():
    provider, cache = CountingProvider(), FakeCache()

    first = run(provider, cache)
    second = run(provider, cache)

    assert first == second
    assert provider.calls == [("Delhi", Period.week)]
    assert cache.set_calls == [("weather:v1:week:delhi", 60)]


def test_location_is_normalised_for_the_cache_key():
    provider, cache = CountingProvider(), FakeCache()

    run(provider, cache, location="  Delhi  ")
    run(provider, cache, location="delhi")

    assert provider.calls == [("  Delhi  ", Period.week)]
    assert cache_key("  Delhi  ", Period.week) == "weather:v1:week:delhi"


def test_period_is_part_of_the_cache_key():
    provider, cache = CountingProvider(), FakeCache()

    run(provider, cache, period=Period.day)
    run(provider, cache, period=Period.week)

    assert provider.calls == [
        ("Delhi", Period.day),
        ("Delhi", Period.week),
    ]


def test_upstream_errors_are_not_cached():
    provider = CountingProvider(error=WeatherUpstreamError("upstream down"))
    cache = FakeCache()
    wrapped = CachingWeatherProvider(provider, cache, ttl_s=60)

    for _ in range(2):
        with pytest.raises(WeatherUpstreamError):
            asyncio.run(wrapped.forecast("Delhi", Period.week))

    assert len(provider.calls) == 2
    assert cache.values == {}


def test_invalid_cached_payload_is_refetched_and_replaced():
    provider, cache = CountingProvider(), FakeCache()
    cache.values[cache_key("Delhi", Period.week)] = "not-json"

    result = run(provider, cache)

    assert result.location.name == "Delhi"
    assert provider.calls == [("Delhi", Period.week)]
    assert cache.values[cache_key("Delhi", Period.week)] != "not-json"


def test_cache_read_failure_falls_back_to_upstream():
    provider, cache = CountingProvider(), FakeCache()
    cache.get_error = ConnectionError("redis down")

    result = run(provider, cache)

    assert result.location.name == "Delhi"
    assert provider.calls == [("Delhi", Period.week)]


def test_cache_write_failure_does_not_break_the_response():
    provider, cache = CountingProvider(), FakeCache()
    cache.set_error = ConnectionError("redis down")

    result = run(provider, cache)

    assert result.location.name == "Delhi"
    assert provider.calls == [("Delhi", Period.week)]

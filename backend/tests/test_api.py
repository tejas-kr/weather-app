"""HTTP contract tests using fake providers (no network, no Ollama)."""

from fastapi.testclient import TestClient

from backend.agent.cache import CachingWeatherProvider
from backend.agent.config import Settings
from backend.agent.providers import PlaceNotFoundError, WeatherUpstreamError
from backend.agent.schemas import Period
from backend.api.dependencies import get_weather_provider
from backend.api.main import create_app
from tests.fakes import FakeWeatherProvider


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_app_wraps_weather_provider_with_redis_cache():
    app = create_app(Settings(cache_enabled=True))

    with TestClient(app):
        assert app.state.cache is not None
        assert isinstance(app.state.weather_provider, CachingWeatherProvider)


def test_cache_can_be_disabled():
    app = create_app(Settings(cache_enabled=False))

    with TestClient(app):
        assert app.state.cache is None
        assert not isinstance(app.state.weather_provider, CachingWeatherProvider)


def test_weather_success(client, weather_provider):
    response = client.get(
        "/api/v1/weather", params={"location": "Delhi", "period": "week"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["location"]["name"] == "Delhi"
    assert body["current"]["temperature"] == 23.7
    assert len(body["days"]) == 1
    assert weather_provider.calls == [("Delhi", Period.week)]


def test_weather_defaults_to_week(client, weather_provider):
    response = client.get("/api/v1/weather", params={"location": "Delhi"})

    assert response.status_code == 200
    assert weather_provider.calls == [("Delhi", Period.week)]


def test_weather_rejects_bad_period(client):
    response = client.get(
        "/api/v1/weather", params={"location": "Delhi", "period": "year"}
    )

    assert response.status_code == 422


def test_weather_rejects_blank_location(client):
    response = client.get("/api/v1/weather", params={"location": "  "})

    assert response.status_code == 422


def test_weather_rejects_unknown_query_field(client):
    response = client.get(
        "/api/v1/weather", params={"location": "Delhi", "units": "imperial"}
    )

    assert response.status_code == 422


def test_unknown_place_maps_to_404(client):
    client.app.dependency_overrides[get_weather_provider] = lambda: FakeWeatherProvider(
        error=PlaceNotFoundError("No place found for 'Atlantis'")
    )

    response = client.get("/api/v1/weather", params={"location": "Atlantis"})

    assert response.status_code == 404
    assert "Atlantis" in response.json()["detail"]


def test_upstream_failure_maps_to_502(client):
    client.app.dependency_overrides[get_weather_provider] = lambda: FakeWeatherProvider(
        error=WeatherUpstreamError("Weather data request failed: 503")
    )

    response = client.get("/api/v1/weather", params={"location": "Delhi"})

    assert response.status_code == 502


def test_agent_success(client, runner):
    response = client.post(
        "/api/v1/agent/ask", json={"question": "Will it rain in Delhi?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "fake-model"
    assert body["answer"] == "answer to: Will it rain in Delhi?"
    assert runner.questions == ["Will it rain in Delhi?"]


def test_agent_rejects_short_question(client):
    response = client.post("/api/v1/agent/ask", json={"question": "hi"})

    assert response.status_code == 422


def test_agent_rejects_unknown_body_field(client):
    response = client.post(
        "/api/v1/agent/ask",
        json={"question": "Will it rain?", "location": "Delhi"},
    )

    assert response.status_code == 422

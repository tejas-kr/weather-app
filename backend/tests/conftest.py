"""Shared fixtures: fake ports so tests never hit the network or Ollama."""

import pytest
from fastapi.testclient import TestClient

from backend.api.dependencies import get_agent_runner, get_weather_provider
from backend.api.main import create_app
from tests.fakes import FakeRunner, FakeWeatherProvider


@pytest.fixture
def weather_provider():
    return FakeWeatherProvider()


@pytest.fixture
def runner():
    return FakeRunner()


@pytest.fixture
def client(weather_provider, runner):
    app = create_app()
    app.dependency_overrides[get_weather_provider] = lambda: weather_provider
    app.dependency_overrides[get_agent_runner] = lambda: runner
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

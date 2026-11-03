"""Provider adapters: the only places that know about external services.

`WeatherProvider` and `LLMProvider` are the ports; the concrete classes are
adapters. The rest of the code depends on the protocols only (Dependency
Inversion), so either side can be swapped without touching business logic.
"""

from __future__ import annotations

import asyncio
from typing import Callable, Protocol

import httpx

from ..weather_forecast import get_weather
from .config import Settings
from .schemas import AssistantMessage, Period, WeatherResponse


class WeatherLookupError(RuntimeError):
    """Base class for failures while fetching weather data."""


class PlaceNotFoundError(WeatherLookupError):
    """The geocoder did not recognise the place name."""


class WeatherUpstreamError(WeatherLookupError):
    """The weather service was unavailable or returned invalid data."""


class WeatherProvider(Protocol):
    async def forecast(self, location: str, period: Period) -> WeatherResponse:
        ...


class OpenMeteoWeatherProvider:
    """Adapter over the synchronous Open-Meteo helper.

    The helper uses `requests` + pandas, so it is offloaded to a worker thread
    to keep the event loop free while other requests are served.
    """

    def __init__(self, fetch: Callable[[str, str], dict] | None = None) -> None:
        self._fetch = fetch or get_weather

    async def forecast(self, location: str, period: Period) -> WeatherResponse:
        raw = await asyncio.to_thread(self._fetch, location, period.value)

        if "error" in raw:
            message = str(raw["error"])
            if message.startswith("No place found"):
                raise PlaceNotFoundError(message)
            raise WeatherUpstreamError(message)

        try:
            return WeatherResponse.model_validate(raw)
        except Exception as exc:  # provider contract violation
            raise WeatherUpstreamError(f"Invalid weather data: {exc}") from exc


class LLMError(RuntimeError):
    """The language model could not be reached or returned an error."""


class LLMProvider(Protocol):
    model: str

    async def chat(
        self, messages: list[dict], tools: list[dict]
    ) -> AssistantMessage:
        ...


class OllamaProvider:
    """Adapter for Ollama's /api/chat tool-calling endpoint."""

    def __init__(
        self, settings: Settings, client: httpx.AsyncClient | None = None
    ) -> None:
        self.model = settings.ollama_model
        self._settings = settings
        self._client = client or httpx.AsyncClient(
            base_url=settings.ollama_url,
            timeout=httpx.Timeout(settings.llm_timeout_s, connect=5.0),
        )
        self._owns_client = client is None

    async def chat(
        self, messages: list[dict], tools: list[dict]
    ) -> AssistantMessage:
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "think": self._settings.llm_think,
            "options": {
                "temperature": 0.2,
                "num_ctx": self._settings.llm_num_ctx,
                "num_predict": self._settings.llm_max_tokens,
            },
        }

        try:
            response = await self._client.post("/api/chat", json=payload)
            if response.status_code == 400 and "think" in payload:
                # Older Ollama builds reject the `think` field.
                payload.pop("think")
                response = await self._client.post("/api/chat", json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"Could not reach Ollama at {self._settings.ollama_url}: {exc}") from exc

        if response.status_code == 404:
            raise LLMError(
                f"Model '{self.model}' is not installed. Run: ollama pull {self.model}"
            )
        if response.status_code >= 400:
            raise LLMError(
                f"Ollama returned {response.status_code}: {response.text[:300]}"
            )

        try:
            return AssistantMessage.model_validate(response.json()["message"])
        except KeyError as exc:
            raise LLMError("Ollama returned no message") from exc

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "OllamaProvider":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

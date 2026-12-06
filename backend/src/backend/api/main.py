"""FastAPI application factory and composition root."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ..agent.cache import CachingWeatherProvider, RedisCache
from ..agent.config import Settings
from ..agent.providers import (
    LLMError,
    OllamaProvider,
    OpenMeteoWeatherProvider,
    PlaceNotFoundError,
    WeatherProvider,
    WeatherUpstreamError,
)
from ..agent.runner import AgentRunner
from ..agent.tools import ToolRegistry, WeatherTool
from .routers import agent, health, weather

DESCRIPTION = """
Ask a local Qwen model for a weather answer, or query the validated forecast
data directly.

* `GET /api/v1/weather` - current conditions + daily min/max, rain, UV, cloud, wind
* `POST /api/v1/agent/ask` - the model calls the `get_weather` tool and answers
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests can pass their own settings or override providers."""
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        llm = OllamaProvider(settings)
        weather_provider: WeatherProvider = OpenMeteoWeatherProvider()
        cache = (
            RedisCache.from_url(
                settings.redis_url, timeout_s=settings.redis_timeout_s
            )
            if settings.cache_enabled
            else None
        )
        if cache is not None:
            weather_provider = CachingWeatherProvider(
                weather_provider, cache, ttl_s=settings.cache_ttl_s
            )
        agent_runner = AgentRunner(
            llm,
            ToolRegistry([WeatherTool(weather_provider)]),
            max_steps=settings.agent_max_steps,
        )

        app.state.settings = settings
        app.state.llm_provider = llm
        app.state.cache = cache
        app.state.weather_provider = weather_provider
        app.state.agent_runner = agent_runner
        try:
            yield
        finally:
            await llm.aclose()
            if cache is not None:
                await cache.aclose()

    app = FastAPI(
        title=settings.api_title,
        version=settings.api_version,
        description=DESCRIPTION,
        lifespan=lifespan,
    )

    app.include_router(health.router)
    app.include_router(weather.router, prefix=settings.api_prefix)
    app.include_router(agent.router, prefix=settings.api_prefix)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.exception_handler(PlaceNotFoundError)
    async def _place_not_found(_: Request, exc: PlaceNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(WeatherUpstreamError)
    async def _weather_upstream(
        _: Request, exc: WeatherUpstreamError
    ) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.exception_handler(LLMError)
    async def _llm_unavailable(_: Request, exc: LLMError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    return app


app = create_app()


def run() -> None:
    """Console entry point: `uv run weather-api`."""
    import uvicorn

    uvicorn.run(
        "backend.api.main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
    )

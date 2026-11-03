"""FastAPI dependencies: the composition root exposes singletons via app.state."""

from typing import Annotated

from fastapi import Depends, Request

from ..agent.providers import WeatherProvider
from ..agent.runner import AgentRunner


def get_weather_provider(request: Request) -> WeatherProvider:
    return request.app.state.weather_provider


def get_agent_runner(request: Request) -> AgentRunner:
    return request.app.state.agent_runner


WeatherProviderDep = Annotated[WeatherProvider, Depends(get_weather_provider)]
AgentRunnerDep = Annotated[AgentRunner, Depends(get_agent_runner)]

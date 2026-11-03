"""Weather endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from ...agent.schemas import WeatherResponse
from ..dependencies import WeatherProviderDep
from ..schemas import WeatherQuery

router = APIRouter(prefix="/weather", tags=["weather"])


@router.get(
    "",
    response_model=WeatherResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a validated forecast",
    responses={
        404: {"description": "Place not found"},
        502: {"description": "Weather upstream unavailable"},
    },
)
async def read_weather(
    query: Annotated[WeatherQuery, Query()],
    provider: WeatherProviderDep,
) -> WeatherResponse:
    """Fetch current conditions plus daily min/max, rain, UV, cloud and wind."""
    return await provider.forecast(query.location, query.period)

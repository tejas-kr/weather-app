"""Pydantic models shared by the agent, the CLI and the HTTP API."""

from __future__ import annotations

import json
from datetime import date
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Period(str, Enum):
    """Supported forecast horizons."""

    day = "day"
    week = "week"
    month = "month"


class Location(BaseModel):
    name: str
    region: str | None = None
    country: str | None = None
    latitude: float
    longitude: float


class CurrentConditions(BaseModel):
    local_time: str = ""
    temperature: float | None = None
    feels_like: float | None = None
    unit: str = "°C"


class Thresholds(BaseModel):
    rain_chance_pct: int
    rain_mm_per_hour: float
    uv_index: int
    cloud_cover_pct: int
    wind_kmh: int


class TimeWindow(BaseModel):
    start: str
    end: str


class RainWindow(TimeWindow):
    max_mm: float
    peak_chance_pct: int


class UvWindow(TimeWindow):
    peak_index: float


class CloudWindow(TimeWindow):
    peak_cover_pct: int


class WindWindow(TimeWindow):
    peak_kmh: int
    peak_gust_kmh: int


class RainInfo(BaseModel):
    is_raining: bool = False
    peak_chance_pct: int = 0
    total_mm: float = 0.0
    windows: list[RainWindow] = Field(default_factory=list)


class UvInfo(BaseModel):
    is_high: bool = False
    peak_index: float = 0.0
    windows: list[UvWindow] = Field(default_factory=list)


class CloudInfo(BaseModel):
    is_cloudy: bool = False
    peak_cover_pct: int = 0
    windows: list[CloudWindow] = Field(default_factory=list)


class WindInfo(BaseModel):
    is_high: bool = False
    peak_kmh: int = 0
    peak_gust_kmh: int = 0
    windows: list[WindWindow] = Field(default_factory=list)


class DayForecast(BaseModel):
    date: date
    weekday: str
    temp_min: float
    temp_max: float
    rain: RainInfo
    high_uv: UvInfo
    cloudy: CloudInfo
    high_wind: WindInfo
    summary: str = ""


class WeatherResponse(BaseModel):
    """Validated forecast returned by the weather provider."""

    location: Location
    current: CurrentConditions
    thresholds: Thresholds
    days: list[DayForecast]


class WeatherToolArgs(BaseModel):
    """Arguments the model may pass to the get_weather tool."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: str = Field(..., min_length=1, max_length=120)
    period: Period = Period.week


class ToolCallFunction(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)

    @field_validator("arguments", mode="before")
    @classmethod
    def _coerce_arguments(cls, value: Any) -> dict[str, Any]:
        # Some providers return arguments as a JSON string instead of an object.
        if isinstance(value, str):
            try:
                value = json.loads(value or "{}")
            except json.JSONDecodeError:
                return {}
        return value or {}


class ToolCall(BaseModel):
    id: str | None = None
    type: str = "function"
    function: ToolCallFunction


class AssistantMessage(BaseModel):
    """Normalised assistant reply, independent of the LLM vendor."""

    model_config = ConfigDict(extra="ignore")

    role: str = "assistant"
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)

    @field_validator("content", mode="before")
    @classmethod
    def _none_content(cls, value: Any) -> str:
        return value or ""

    @field_validator("tool_calls", mode="before")
    @classmethod
    def _none_tool_calls(cls, value: Any) -> list[Any]:
        return value or []


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    ok: bool = True


class ToolResult(BaseModel):
    """Outcome of a tool execution, fed back to the model."""

    ok: bool = True
    content: str


class AgentResult(BaseModel):
    answer: str
    model: str = ""
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)

"""Tool abstraction and registry.

Adding a capability means adding a new `Tool` and registering it; the agent
runner and the API stay untouched (Open/Closed Principle).
"""

from __future__ import annotations

from typing import Any, Iterable, Protocol

from pydantic import ValidationError

from .providers import PlaceNotFoundError, WeatherProvider, WeatherUpstreamError
from .schemas import Period, ToolResult, WeatherResponse, WeatherToolArgs


class Tool(Protocol):
    name: str
    description: str
    parameters: dict[str, Any]

    async def run(self, **arguments: Any) -> ToolResult:
        ...


class WeatherTool:
    """Exposes the forecast as a model-callable tool."""

    name = "get_weather"
    description = (
        "Get real current conditions plus a daily forecast for a place: "
        "current temperature, daily min/max temperature, rain, UV index, "
        "cloud cover and wind (with hourly time windows where thresholds "
        "are crossed)."
    )
    parameters = {
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": "City or place name, e.g. 'Delhi' or 'Berlin, Germany'.",
            },
            "period": {
                "type": "string",
                "enum": [p.value for p in Period],
                "description": (
                    "day = today (1 day), week = 7 days, month = 16 days. "
                    "For 'next N days' use day if N<=1, week if N<=7, "
                    "otherwise month. Defaults to week."
                ),
            },
        },
        "required": ["location"],
    }

    def __init__(self, weather: WeatherProvider) -> None:
        self._weather = weather

    async def run(self, **arguments: Any) -> ToolResult:
        try:
            args = WeatherToolArgs.model_validate(arguments)
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                for err in exc.errors()
            )
            return ToolResult(
                ok=False, content=f"Error: invalid arguments for get_weather: {details}"
            )

        try:
            data = await self._weather.forecast(args.location, args.period)
        except PlaceNotFoundError as exc:
            return ToolResult(ok=False, content=f"Error: {exc}")
        except WeatherUpstreamError as exc:
            return ToolResult(
                ok=False, content=f"Error: weather service unavailable ({exc})"
            )

        return ToolResult(content=compact_weather(data))


class ToolRegistry:
    """Name -> tool lookup plus the JSON schemas sent to the model."""

    def __init__(self, tools: Iterable[Tool] = ()) -> None:
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"Duplicate tool name: {tool.name}")
            self._tools[tool.name] = tool
        self._schemas = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in self._tools.values()
        ]

    def schemas(self) -> list[dict]:
        return self._schemas

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)


def compact_weather(data: WeatherResponse) -> str:
    """Render the forecast as short lines the small model can digest."""
    loc = data.location
    where = ", ".join(part for part in (loc.name, loc.country) if part)
    cur = data.current
    lines = [
        f"Location: {where}",
        f"Now: {cur.temperature}{cur.unit} "
        f"(feels like {cur.feels_like}{cur.unit}) at {cur.local_time}",
    ]

    for day in data.days:
        line = day.summary
        windows = []
        for label, found in (
            ("rain", day.rain.windows),
            ("UV", day.high_uv.windows),
            ("cloud", day.cloudy.windows),
            ("wind", day.high_wind.windows),
        ):
            for window in found:
                windows.append(f"{label} {window.start}-{window.end}")
        if windows:
            line += " | windows: " + ", ".join(windows)
        lines.append(line)

    lines.append(
        "Use this data to answer the question now; do not call the tool again."
    )
    return "\n".join(lines)

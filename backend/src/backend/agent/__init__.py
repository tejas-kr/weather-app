"""Shared agent core: schemas, providers, tools and the agent loop."""

from .config import Settings
from .providers import (
    LLMError,
    LLMProvider,
    OllamaProvider,
    OpenMeteoWeatherProvider,
    PlaceNotFoundError,
    WeatherLookupError,
    WeatherProvider,
    WeatherUpstreamError,
)
from .runner import AgentRunner
from .schemas import (
    AgentResult,
    AssistantMessage,
    Period,
    ToolCall,
    ToolCallRecord,
    ToolResult,
    WeatherResponse,
)
from .tools import Tool, ToolRegistry, WeatherTool

__all__ = [
    "AgentResult",
    "AgentRunner",
    "AssistantMessage",
    "LLMError",
    "LLMProvider",
    "OllamaProvider",
    "OpenMeteoWeatherProvider",
    "Period",
    "PlaceNotFoundError",
    "Settings",
    "Tool",
    "ToolCall",
    "ToolCallRecord",
    "ToolRegistry",
    "ToolResult",
    "WeatherLookupError",
    "WeatherProvider",
    "WeatherResponse",
    "WeatherTool",
    "WeatherUpstreamError",
]

"""HTTP request/response models."""

from pydantic import BaseModel, ConfigDict, Field

from ..agent.schemas import Period, ToolCallRecord


class WeatherQuery(BaseModel):
    """Query parameters for GET /weather."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="City or place name, e.g. 'Delhi'.",
        examples=["Delhi"],
    )
    period: Period = Field(
        Period.week,
        description="day = today, week = 7 days, month = 16 days.",
    )


class AgentRequest(BaseModel):
    """Body for POST /agent/ask."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="A natural-language weather question.",
        examples=["Will it rain in Delhi this week?"],
    )


class AgentResponse(BaseModel):
    model: str
    answer: str
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str = "ok"

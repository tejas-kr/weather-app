"""Agent endpoints."""

from fastapi import APIRouter, status

from ..dependencies import AgentRunnerDep
from ..schemas import AgentRequest, AgentResponse

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post(
    "/ask",
    response_model=AgentResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask the local Qwen agent a weather question",
    responses={503: {"description": "Ollama unavailable"}},
)
async def ask_agent(
    payload: AgentRequest,
    runner: AgentRunnerDep,
) -> AgentResponse:
    """Run the tool-calling loop and return the model's answer."""
    result = await runner.ask(payload.question)
    return AgentResponse(
        model=result.model,
        answer=result.answer,
        tool_calls=result.tool_calls,
    )

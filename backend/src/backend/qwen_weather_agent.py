"""CLI wrapper around the shared agent core.

Run:
    uv run python -m backend.qwen_weather_agent
    uv run python -m backend.qwen_weather_agent "Forecast for Delhi this week"
    uv run weather-agent "Will it rain in Berlin?"

Environment:
    OLLAMA_URL, OLLAMA_MODEL, QWEN_THINK, AGENT_MAX_STEPS (see agent/config.py)
"""

import asyncio
import json
import sys

from .agent import (
    AgentRunner,
    LLMError,
    OllamaProvider,
    OpenMeteoWeatherProvider,
    Settings,
    ToolCallRecord,
    ToolRegistry,
    WeatherTool,
)


def _trace(record: ToolCallRecord) -> None:
    args = json.dumps(record.arguments, ensure_ascii=False)
    print(f"  -> {record.name}({args})", file=sys.stderr, flush=True)
    print("  <- ok" if record.ok else "  <- failed", file=sys.stderr, flush=True)


async def _ask(question: str) -> str:
    settings = Settings.from_env()
    async with OllamaProvider(settings) as llm:
        runner = AgentRunner(
            llm,
            ToolRegistry([WeatherTool(OpenMeteoWeatherProvider())]),
            max_steps=settings.agent_max_steps,
            on_tool_call=_trace,
        )
        result = await runner.ask(question)
        return result.answer


def main() -> None:
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        try:
            question = input("Ask about the weather: ").strip()
        except (EOFError, KeyboardInterrupt):
            return
    if not question:
        return

    try:
        answer = asyncio.run(_ask(question))
    except LLMError as exc:
        raise SystemExit(str(exc))

    print("\n" + (answer or "(the model returned an empty answer)"))


if __name__ == "__main__":
    main()

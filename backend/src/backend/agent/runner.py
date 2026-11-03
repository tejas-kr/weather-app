"""Provider-agnostic agent loop."""

from __future__ import annotations

import json
from typing import Any, Callable

from .providers import LLMProvider
from .schemas import AgentResult, AssistantMessage, ToolCallRecord
from .tools import ToolRegistry

SYSTEM_PROMPT = """You are a weather assistant with one tool: get_weather.

Always call get_weather before answering a weather question. Pick the closest
period (day/week/month) and call it immediately.

The tool returns real measured values. Never invent numbers and never say a
value is null; if it is below the alert threshold, give the measured value and
say it is below the threshold.

Report the current temperature (and feels-like), then per day: low/high
temperature, rain (mm and peak chance), UV index, cloud cover, wind speed and
gusts. Include the time windows when rain, high UV, cloud or high wind cross
the thresholds. Use the unit returned by the tool.

Answer in a few short lines. No reasoning, analysis or preamble."""

_ANSWER_NUDGE = "Answer now in a few short lines using the data you have."
_DUPLICATE_NUDGE = (
    "You already called this tool with these arguments. "
    "Answer the user now using the data above."
)
_MAX_STEPS_FALLBACK = (
    "Stopped: the model kept requesting tools without producing an answer."
)


def strip_reasoning(text: str) -> str:
    """Drop inline reasoning some Qwen3 templates leave in the content."""
    for marker in ("<｜end▁of▁thinking｜>", "</think>"):
        if marker in text:
            text = text.rsplit(marker, 1)[1]
    return text.strip()


class AgentRunner:
    """Runs the tool-calling loop for any `LLMProvider` + `ToolRegistry`."""

    def __init__(
        self,
        llm: LLMProvider,
        tools: ToolRegistry,
        *,
        system_prompt: str = SYSTEM_PROMPT,
        max_steps: int = 4,
        on_tool_call: Callable[[ToolCallRecord], None] | None = None,
    ) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        self._llm = llm
        self._tools = tools
        self._system_prompt = system_prompt
        self._max_steps = max_steps
        self._on_tool_call = on_tool_call

    @property
    def model(self) -> str:
        return getattr(self._llm, "model", "")

    async def ask(self, question: str) -> AgentResult:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": question},
        ]
        records: list[ToolCallRecord] = []
        seen: set[tuple[str, str]] = set()

        for _ in range(self._max_steps):
            message = await self._llm.chat(messages, self._tools.schemas())
            messages.append(self._history_entry(message))

            if not message.tool_calls:
                answer = strip_reasoning(message.content)
                if answer:
                    return AgentResult(
                        answer=answer, model=self.model, tool_calls=records
                    )
                # The model spent its budget thinking and produced no answer.
                messages.append({"role": "user", "content": _ANSWER_NUDGE})
                continue

            for call in message.tool_calls:
                record, content = await self._execute(
                    call.function.name, call.function.arguments, seen
                )
                records.append(record)
                if self._on_tool_call is not None:
                    self._on_tool_call(record)
                messages.append(
                    {
                        "role": "tool",
                        "tool_name": record.name,
                        "content": content,
                    }
                )

        return AgentResult(
            answer=_MAX_STEPS_FALLBACK, model=self.model, tool_calls=records
        )

    async def _execute(
        self,
        name: str,
        arguments: dict[str, Any],
        seen: set[tuple[str, str]],
    ) -> tuple[ToolCallRecord, str]:
        key = (name, json.dumps(arguments, sort_keys=True, default=str))
        if key in seen:
            return (
                ToolCallRecord(name=name, arguments=arguments),
                _DUPLICATE_NUDGE,
            )
        seen.add(key)

        tool = self._tools.get(name)
        if tool is None:
            return (
                ToolCallRecord(name=name, arguments=arguments, ok=False),
                f"Error: unknown tool '{name}'.",
            )

        try:
            result = await tool.run(**arguments)
        except Exception as exc:  # a tool bug must not kill the conversation
            return (
                ToolCallRecord(name=name, arguments=arguments, ok=False),
                f"Error: {exc}",
            )

        return (
            ToolCallRecord(name=name, arguments=arguments, ok=result.ok),
            result.content,
        )

    @staticmethod
    def _history_entry(message: AssistantMessage) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "role": "assistant",
            "content": message.content,
        }
        if message.tool_calls:
            entry["tool_calls"] = [
                {
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    }
                }
                for call in message.tool_calls
            ]
        return entry

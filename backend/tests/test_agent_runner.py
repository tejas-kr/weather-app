"""Agent loop tests with a scripted model and a recording tool."""

import asyncio

from backend.agent.runner import AgentRunner
from backend.agent.schemas import (
    AssistantMessage,
    ToolCall,
    ToolCallFunction,
    ToolResult,
)
from backend.agent.tools import ToolRegistry


class ScriptedLLM:
    model = "scripted"

    def __init__(self, replies):
        self._replies = list(replies)
        self.requests = []

    async def chat(self, messages, tools):
        self.requests.append({"messages": list(messages), "tools": tools})
        return self._replies.pop(0)


class RecordingTool:
    name = "get_weather"
    description = "fake tool"
    parameters = {"type": "object", "properties": {}}

    def __init__(self, result=None, error=None):
        self.result = result or ToolResult(content="forecast data")
        self.error = error
        self.calls = []

    async def run(self, **arguments):
        self.calls.append(arguments)
        if self.error is not None:
            raise self.error
        return self.result


def call(**arguments):
    return AssistantMessage(
        tool_calls=[ToolCall(function=ToolCallFunction(name="get_weather", arguments=arguments))]
    )


def ask(llm, tool, question="weather?"):
    runner = AgentRunner(llm, ToolRegistry([tool]), max_steps=3)
    return asyncio.run(runner.ask(question))


def test_executes_tool_then_returns_answer():
    llm = ScriptedLLM([call(location="Delhi"), AssistantMessage(content="Sunny")])
    tool = RecordingTool()

    result = ask(llm, tool)

    assert result.answer == "Sunny"
    assert result.model == "scripted"
    assert tool.calls == [{"location": "Delhi"}]
    assert result.tool_calls[0].name == "get_weather"
    assert result.tool_calls[0].ok is True

    # The tool output was handed back to the model on the second turn.
    last_messages = llm.requests[1]["messages"]
    assert last_messages[-1]["role"] == "tool"
    assert last_messages[-1]["content"] == "forecast data"


def test_duplicate_tool_calls_are_executed_once():
    duplicate = AssistantMessage(tool_calls=[
        ToolCall(function=ToolCallFunction(name="get_weather", arguments={"location": "Delhi"})),
        ToolCall(function=ToolCallFunction(name="get_weather", arguments={"location": "Delhi"})),
    ])
    llm = ScriptedLLM([duplicate, AssistantMessage(content="Done")])
    tool = RecordingTool()

    result = ask(llm, tool)

    assert tool.calls == [{"location": "Delhi"}]
    assert len(result.tool_calls) == 2
    assert result.answer == "Done"


def test_unknown_tool_is_reported_without_crashing():
    unknown = AssistantMessage(tool_calls=[
        ToolCall(function=ToolCallFunction(name="missing", arguments={}))
    ])
    llm = ScriptedLLM([unknown, AssistantMessage(content="Recovered")])

    result = ask(llm, RecordingTool())

    assert result.answer == "Recovered"
    assert result.tool_calls[0].ok is False


def test_tool_exception_is_reported_without_crashing():
    llm = ScriptedLLM([call(location="Delhi"), AssistantMessage(content="Recovered")])
    tool = RecordingTool(error=RuntimeError("boom"))

    result = ask(llm, tool)

    assert result.answer == "Recovered"
    assert result.tool_calls[0].ok is False


def test_empty_answer_is_nudged_then_retried():
    llm = ScriptedLLM([AssistantMessage(content=""), AssistantMessage(content="Done")])
    tool = RecordingTool()

    result = ask(llm, tool)

    assert result.answer == "Done"
    assert len(llm.requests) == 2
    assert llm.requests[1]["messages"][-1]["role"] == "user"


def test_stops_after_max_steps():
    llm = ScriptedLLM([call(location="A"), call(location="B"), call(location="C")])
    tool = RecordingTool()

    result = ask(llm, tool)

    assert result.answer.startswith("Stopped:")
    assert len(tool.calls) == 3

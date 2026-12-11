import asyncio

import pytest
from langchain_core.messages import AIMessage

from api_agent.agent.graph import Agent
from api_agent.execution.executor import ToolResult
from api_agent.registry.models import OpenAPIBinding, Source, ToolSpec
from api_agent.registry.registry import Registry


class StaticModel:
    def __init__(self, response):
        self.response = response

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.response


class CounterExecutor:
    count = 0

    async def invoke(self, *args, **kwargs):
        self.count += 1
        return ToolResult({}, 200, 0)


def make_registry():
    registry = Registry()
    tool = ToolSpec(
        tool_id="p:check", name="p_check", description="Check status.", source_id="p",
        execution_schema={"type": "object"}, model_schema={"type": "object"}, schema_hash="x",
        binding=OpenAPIBinding(
            component_name="check", method="GET", path="/check", origin="https://example.com",
        ),
    )
    registry.register(Source("p", "x", "x", {}, "https://example.com", (tool,)))
    return registry


@pytest.mark.asyncio
@pytest.mark.parametrize(("response", "termination", "calls"), [
    (AIMessage(content=""), "model_no_answer", 0),
    (AIMessage(content="", tool_calls=[{"name": "unknown", "args": {}, "id": "a"}]), "tool_not_found", 0),
    (AIMessage(content="", tool_calls=[{"name": "p_check", "args": {}, "id": "a"}]), "step_limit", 1),
])
async def test_agent_terminates_at_expected_boundary(response, termination, calls):
    executor = CounterExecutor()
    result = await Agent(make_registry(), executor, StaticModel(response), max_steps=1).run("Check.")
    assert result.termination == termination
    assert executor.count == calls


@pytest.mark.asyncio
async def test_run_propagates_cancellation_without_executing_tools():
    started = asyncio.Event()

    class WaitingModel(StaticModel):
        async def ainvoke(self, messages):
            started.set()
            await asyncio.Future()

    executor = CounterExecutor()
    run = asyncio.create_task(Agent(make_registry(), executor, WaitingModel(None)).run("Check."))
    await asyncio.wait_for(started.wait(), timeout=5)
    run.cancel()
    with pytest.raises(asyncio.CancelledError):
        await run
    assert executor.count == 0

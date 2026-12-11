import json

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from api_agent.agent.graph import Agent
from api_agent.registry.registry import Registry


class ScriptedModel:
    """An explicitly fake model driven by observed tool results."""

    def bind_tools(self, tools):
        assert {tool["function"]["name"] for tool in tools} == {
            "directory_get_current_id", "verifier_verify_id",
        }
        return self

    async def ainvoke(self, messages):
        observations = [message for message in messages if isinstance(message, ToolMessage)]
        if not observations:
            return AIMessage(content="", tool_calls=[{
                "name": "directory_get_current_id", "args": {}, "id": "discover",
            }])
        if len(observations) == 1:
            assert observations[0].tool_call_id == "discover"
            value = json.loads(observations[0].content)["lookup_id"]
            return AIMessage(content="", tool_calls=[{
                "name": "verifier_verify_id", "args": {"lookup_id": value}, "id": "verify",
            }])
        assert observations[1].tool_call_id == "verify"
        return AIMessage(content="Verified" if json.loads(observations[1].content)["verified"] else "Failed")


@pytest.mark.asyncio
async def test_fake_model_uses_first_real_http_result_at_second_origin(two_service_chain):
    register, executor, lookup_id = two_service_chain
    registry = Registry()
    agent = Agent(registry, executor, ScriptedModel())
    await register(registry)
    result = await agent.run("Retrieve and verify the lookup ID.")
    assert result.termination == "completed"
    assert result.answer == "Verified"
    assert result.steps[1].arguments["lookup_id"] == lookup_id
    assert result.steps[1].result == {"verified": True}

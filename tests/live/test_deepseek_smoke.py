import pytest
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from api_agent.adapters.deepseek import deepseek_model
from api_agent.config import Settings


@tool
def add_integers(first: int, second: int) -> int:
    """Return the sum of two integers."""
    return first + second


@pytest.mark.live
@pytest.mark.asyncio
async def test_deepseek_returns_native_tool_call_and_accepts_tool_result():
    settings = Settings()
    if not settings.run_live_tests:
        pytest.skip("Set RUN_LIVE_TESTS=1 to enable DeepSeek Live")
    if settings.deepseek_api_key is None or not settings.deepseek_api_key.get_secret_value().strip():
        pytest.skip("DEEPSEEK_API_KEY is missing")
    if not (settings.deepseek_model or "").strip():
        pytest.skip("DEEPSEEK_MODEL is missing")

    model = deepseek_model(settings)
    request = HumanMessage(content="Use the available tool to add 17 and 25, then report the sum.")
    response = await model.bind_tools([add_integers], tool_choice=add_integers.name).ainvoke(
        [request]
    )
    assert not response.invalid_tool_calls
    (call,) = response.tool_calls
    assert call["id"]
    assert call["name"] == add_integers.name
    assert sorted(call["args"].values()) == [17, 25]
    observation = await add_integers.ainvoke(call)
    assert isinstance(observation, ToolMessage)
    assert observation.tool_call_id == call["id"]
    result = await model.bind_tools([add_integers], tool_choice="none").ainvoke(
        [request, response, observation]
    )
    assert "42" in result.text

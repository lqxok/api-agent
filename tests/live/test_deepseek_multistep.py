from pathlib import Path

import pytest

from api_agent.adapters.deepseek import deepseek_model
from api_agent.agent.graph import Agent
from api_agent.config import Settings
from api_agent.observability.trace import TraceWriter
from api_agent.registry.registry import Registry


@pytest.mark.live
@pytest.mark.asyncio
async def test_deepseek_chains_real_http_calls_between_two_origins(two_service_chain):
    settings = Settings()
    if not settings.run_live_tests or not settings.deepseek_api_key or not settings.deepseek_model:
        pytest.skip("DeepSeek Live opt-in and credentials required")
    register, executor, lookup_id = two_service_chain
    registry = Registry()
    await register(registry)
    trace = TraceWriter(Path("data/traces/live"), secrets=(settings.deepseek_api_key.get_secret_value(),))
    result = await Agent(registry, executor, deepseek_model(settings), trace=trace).run(
        "Retrieve the current lookup ID from the directory service and then use that returned ID "
        "with the verification service. Tell me whether the verification service accepted the ID."
    )
    assert result.termination == "completed", f"{result.run_id}: {result.answer}"
    assert [step.tool for step in result.steps] == ["directory_get_current_id", "verifier_verify_id"]
    assert result.steps[0].result["lookup_id"] == lookup_id
    assert result.steps[1].arguments["lookup_id"] == lookup_id
    assert result.steps[1].result == {"verified": True}

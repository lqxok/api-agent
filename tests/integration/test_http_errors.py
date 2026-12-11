import asyncio
import json
from pathlib import Path

import httpx2
import pytest

from api_agent.execution.errors import AgentError
from api_agent.execution.executor import Executor, _safe_path
from api_agent.execution.security import URLPolicy
from api_agent.importers.openapi import prepare_source

BASE = "http://127.0.0.1:8002"


@pytest.mark.parametrize("path", ["/items/%2e%2e", "/items/a%252fb", "/items/a%5Cb", "/items/%00"])
def test_route_policy_rejects_ambiguous_decoding(path):
    assert not _safe_path(path)
    assert _safe_path("/items/north%20wind")


async def build():
    fixture = Path(__file__).parents[1] / "fixtures" / "openapi" / "smoke.json"
    spec = json.loads(fixture.read_text(encoding="utf-8"))
    policy = URLPolicy(test_origins=frozenset({BASE}))
    source = await prepare_source(spec, "demo", policy, base_url=BASE)
    return policy, source, source.tools[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "correctable"), [(302, False), (400, True), (500, False)])
async def test_http_error_is_bounded_and_redirect_is_never_followed(status, correctable):
    policy, source, tool = await build()
    requests = []

    def handle(request):
        requests.append(request)
        return httpx2.Response(status, text="sensitive body", headers={"Location": "https://outside.test/"})

    executor = Executor(policy, transport=httpx2.MockTransport(handle))
    with pytest.raises(AgentError, match=f"HTTP {status}") as error:
        await executor.invoke(tool, source, {"item_id": 7})
    assert error.value.correctable == correctable
    assert "sensitive body" not in str(error.value)
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_invalid_args_never_reach_transport_and_big_response_is_rejected():
    policy, source, tool = await build()
    calls = []

    def handle(request):
        calls.append(request)
        return httpx2.Response(200, text="x" * 128)

    executor = Executor(policy, transport=httpx2.MockTransport(handle), response_limit=64)
    with pytest.raises(AgentError, match="required"):
        await executor.invoke(tool, source, {})
    assert not calls
    with pytest.raises(AgentError, match="byte limit"):
        await executor.invoke(tool, source, {"item_id": 7})
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_tool_timeout_is_normalized():
    policy, source, tool = await build()

    async def slow(request):
        await asyncio.sleep(2)
        return httpx2.Response(200, json={"item_id": 7})

    executor = Executor(policy, transport=httpx2.MockTransport(slow), timeout=0.25)
    with pytest.raises(AgentError) as error:
        await executor.invoke(tool, source, {"item_id": 7})
    assert error.value.code == "tool_timeout"

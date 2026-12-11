import asyncio
import json
from pathlib import Path

import httpx2
import pytest
from langchain_core.messages import AIMessage

from api_agent.agent.graph import Agent
from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.importers.openapi import prepare_source
from api_agent.observability.trace import TraceWriter
from api_agent.registry.registry import Registry


@pytest.mark.asyncio
async def test_write_timeout_is_not_replayed_even_if_trace_cannot_be_written(tmp_path):
    file = Path(__file__).parents[1] / "fixtures" / "openapi" / "local_api.json"
    spec = json.loads(file.read_text(encoding="utf-8"))
    base = "http://127.0.0.1:8001"
    policy = URLPolicy(test_origins=frozenset({base}))
    registry = Registry()
    registry.register(await prepare_source(spec, "records", policy, base_url=base, allow_writes=True))
    sent = []

    async def handle(request):
        sent.append(request)
        await asyncio.sleep(4)
        return httpx2.Response(200, json={"ok": True})

    class Model:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            return AIMessage(content="", tool_calls=[{
                "name": "records_create_record", "id": "write-1",
                "args": {"id__path": "route", "id": "payload", "count": 1, "X-Label": "test"},
            }])

    invalid_trace_dir = tmp_path / "existing-file"
    invalid_trace_dir.touch()
    executor = Executor(policy, timeout=0.65, transport=httpx2.MockTransport(handle))
    result = await Agent(registry, executor, Model(), trace=TraceWriter(invalid_trace_dir)).run("Create a record.")
    assert result.termination == "tool_timeout"
    assert result.corrections == 0
    assert [request.method for request in sent] == ["POST"]

import json
from pathlib import Path

import httpx2
import pytest

from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.importers.openapi import prepare_source


@pytest.mark.asyncio
async def test_fastmcp_maps_path_query_header_and_body_to_http():
    spec_file = Path(__file__).parents[1] / "fixtures" / "openapi" / "local_api.json"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    base = "http://127.0.0.1:8001"
    policy = URLPolicy(test_origins=frozenset({base}))
    source = await prepare_source(spec, "records", policy, base_url=base, allow_writes=True)
    (tool,) = source.tools
    calls = []

    def handle(request):
        calls.append(request)
        return httpx2.Response(200, json={"ok": True})

    adapter = Executor(policy, transport=httpx2.MockTransport(handle))
    result = await adapter.invoke(tool, source, {
        "id__path": "a b", "id": "body", "count": 2, "X-Label": "demo", "fields": ["x", "y"],
    })
    (request,) = calls
    assert request.method == "POST"
    assert request.url.raw_path.split(b"?")[0] == b"/records/a%20b"
    assert request.url.params["fields"] == "x,y"
    assert request.headers["X-Label"] == "demo"
    assert request.headers["Content-Type"] == "application/json"
    assert json.loads(request.content) == {"id": "body", "count": 2}
    assert result.content == {"ok": True} and result.status_code == 200

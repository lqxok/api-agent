import json
from pathlib import Path

import httpx2
import pytest
from langchain_core.messages import ToolMessage

from api_agent.adapters.fastmcp import openapi_server
from api_agent.adapters.mcp import mcp_tools


@pytest.mark.asyncio
async def test_openapi_to_langchain_tool_round_trip():
    spec_path = Path(__file__).parents[1] / "fixtures" / "openapi" / "smoke.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    requests = []

    def upstream(request: httpx2.Request) -> httpx2.Response:
        requests.append((request.method, request.url.path))
        if request.url.path == "/items/7":
            return httpx2.Response(200, json={"item_id": 7})
        return httpx2.Response(404, json={"message": "fixture private error detail"})

    async with httpx2.AsyncClient(
        base_url="https://smoke.example.test",
        transport=httpx2.MockTransport(upstream),
    ) as client:
        server = openapi_server(spec, client, name="dependency-smoke")
        async with mcp_tools(server) as tools:
            (tool,) = tools
            assert tool.name == "get_item"
            assert "Get a test item by ID" in tool.description
            assert tool.args_schema["required"] == ["item_id"]
            assert tool.args_schema["properties"]["item_id"]["type"] == "integer"

            def call(item_id: int) -> dict:
                return {
                    "type": "tool_call",
                    "name": tool.name,
                    "args": {"item_id": item_id},
                    "id": f"call-{item_id}",
                }

            success = await tool.ainvoke(call(7))
            failure = await tool.ainvoke(call(8))
            assert isinstance(success, ToolMessage)
            assert success.status == "success"
            assert success.tool_call_id == "call-7"
            assert success.artifact["structured_content"] == {"item_id": 7}
            assert isinstance(failure, ToolMessage)
            assert failure.status == "error"
            assert failure.tool_call_id == "call-8"
            assert "fixture private error detail" not in str(failure.content)

    assert requests == [("GET", "/items/7"), ("GET", "/items/8")]

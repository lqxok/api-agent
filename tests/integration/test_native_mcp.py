import asyncio
import socket
from pathlib import Path

import pytest
import uvicorn
from fastmcp import FastMCP

from api_agent.adapters.native_mcp import prepare_native_mcp
from api_agent.execution.errors import AgentError
from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.registry.models import MCPConnection
from api_agent.registry.registry import Registry


@pytest.mark.asyncio
async def test_trusted_stdio_mcp_discovers_only_approved_tools_and_dispatches():
    script = Path(__file__).parents[1] / "fixtures" / "mcp" / "arithmetic.py"
    policy = URLPolicy()
    source = await prepare_native_mcp(MCPConnection(script=script), "math", policy, include={"add"})
    registry = Registry()
    registry.register(source)
    ((tool, binding_source),) = registry.snapshot().values()
    assert tool.name.startswith("math_add_")
    assert tool.binding.kind == "mcp"
    result = await Executor(policy).invoke(tool, binding_source, {"left": 2, "right": 5})
    assert result.content == {"sum": 7}
    assert result.status_code is None


@pytest.mark.asyncio
async def test_streamable_http_mcp_uses_a_fixed_local_test_origin():
    upstream = FastMCP("Echo")

    @upstream.tool
    def echo(text: str) -> dict[str, str]:
        """Echo text."""
        return {"text": text}

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        connection = MCPConnection(endpoint=origin + "/mcp")
        with pytest.raises(AgentError, match="allowlist"):
            await prepare_native_mcp(connection, "echo", URLPolicy(), include={"echo"})
        policy = URLPolicy(test_origins=frozenset({origin}))
        app = upstream.http_app(transport="streamable-http", stateless_http=True)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        serving = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    await asyncio.sleep(0.01)
            source = await prepare_native_mcp(connection, "echo", policy, include={"echo"})
            result = await Executor(policy).invoke(source.tools[0], source, {"text": "round trip"})
            assert result.content == {"text": "round trip"}
        finally:
            server.should_exit = True
            await asyncio.wait_for(serving, timeout=10)

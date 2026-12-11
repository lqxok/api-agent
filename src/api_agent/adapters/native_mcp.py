"""Expose explicitly approved MCP tools through the common source catalog."""

import asyncio
import hashlib
import re
from urllib.parse import urlsplit

import httpx2
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport, StreamableHttpTransport

from api_agent.adapters.mcp import mcp_tools
from api_agent.execution.errors import AgentError
from api_agent.execution.security import URLPolicy
from api_agent.execution.validation import normalize_schema
from api_agent.importers.openapi import _verify_refs, fingerprint
from api_agent.registry.models import MCPBinding, MCPConnection, Source, ToolSpec


def native_client(connection: MCPConnection, policy: URLPolicy) -> Client:
    """Choose a configured transport without accepting instructions from the model."""
    if connection.script:
        return Client(PythonStdioTransport(
            connection.script, env={}, cwd=str(connection.script.parent), keep_alive=False,
        ), timeout=12)
    if not connection.endpoint:
        raise AgentError("invalid_config", "MCP requires a local script or a fixed HTTP endpoint.")
    endpoint = urlsplit(connection.endpoint)

    def factory(
        headers: dict[str, str] | None = None, **_: object,
    ) -> httpx2.AsyncClient:
        async def guard(request: httpx2.Request) -> None:
            target = urlsplit(str(request.url))
            if (target.scheme, target.netloc, target.path) != (
                endpoint.scheme, endpoint.netloc, endpoint.path,
            ):
                raise AgentError("policy_denied", "MCP request left its approved endpoint.")
            await policy.check(str(request.url))

        return httpx2.AsyncClient(
            headers=headers, trust_env=False, follow_redirects=False,
            timeout=httpx2.Timeout(15, connect=5), event_hooks={"request": [guard]},
        )

    return Client(StreamableHttpTransport(
        connection.endpoint, httpx_client_factory=factory, max_sse_event_size=2 * 1024**2,
    ), timeout=12)


async def prepare_native_mcp(
    connection: MCPConnection, source_id: str, policy: URLPolicy, *, include: set[str],
) -> Source:
    """Discover an explicit subset of tools and prepare schemas for safe model binding."""
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,23}", source_id) or not 1 <= len(include) <= 32:
        raise AgentError("invalid_config", "MCP needs a valid source ID and 1 to 32 approved tool names.")
    if bool(connection.script) == bool(connection.endpoint):
        raise AgentError("invalid_config", "Select one MCP transport.")
    endpoint = connection.endpoint
    if endpoint:
        try:
            if urlsplit(endpoint).query:
                raise AgentError("policy_denied", "MCP endpoint must not contain a query string.")
        except ValueError:
            raise AgentError("policy_denied", "Invalid MCP endpoint.") from None
        origin = await policy.check(endpoint)
        revision = fingerprint(endpoint)
    else:
        origin = "stdio"
        try:
            async with asyncio.timeout(5):
                raw = await asyncio.to_thread(connection.script.read_bytes)
        except (OSError, TimeoutError):
            raise AgentError("invalid_config", "Unable to read the approved MCP script.") from None
        revision = hashlib.sha256(raw).hexdigest()
    specs = []
    try:
        async with asyncio.timeout(15), mcp_tools(native_client(connection, policy)) as tools:
            available = {item.name: item for item in tools}
            if not include.issubset(available):
                raise AgentError("invalid_filter", "An approved MCP tool is not present on the server.")
            for raw_name in sorted(include):
                item = available[raw_name]
                execution = item.args_schema
                if not isinstance(execution, dict):
                    raise AgentError("invalid_spec", "MCP tool did not provide a JSON input schema.")
                _verify_refs(execution)
                model, warnings, compatible = normalize_schema(execution)
                # Native schemas may be untrusted. A rejected reference is not exposed or invoked.
                short = re.sub(r"[^a-z0-9]+", "_", raw_name.lower()).strip("_")[:27] or "tool"
                public_name = f"{source_id}_{short}_{fingerprint(raw_name)[:8]}"
                specs.append(ToolSpec(
                    tool_id=f"{source_id}:{raw_name}", name=public_name,
                    description=item.description[:1200], source_id=source_id,
                    execution_schema=execution, model_schema=model, schema_hash=fingerprint(execution),
                    binding=MCPBinding(component_name=raw_name, path=raw_name, origin=origin),
                    warnings=warnings, model_compatible=compatible,
                ))
    except AgentError:
        raise
    except Exception:
        raise AgentError("mcp_unavailable", "Unable to discover tools on the configured MCP server.") from None
    combined = fingerprint({
        "transport": revision, "tools": [(item.tool_id, item.schema_hash, item.description) for item in specs],
    })
    return Source(source_id, combined, combined, {}, origin, tuple(specs), mcp_connection=connection)

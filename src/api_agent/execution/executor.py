"""Execute only registered OpenAPI bindings through FastMCP."""

import asyncio
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from time import perf_counter
from typing import Any
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import httpx2

from api_agent.adapters.fastmcp import openapi_server
from api_agent.adapters.mcp import mcp_tools
from api_agent.adapters.native_mcp import native_client
from api_agent.execution.errors import AgentError
from api_agent.execution.security import URLPolicy
from api_agent.execution.validation import validate_arguments
from api_agent.importers.openapi import fingerprint
from api_agent.registry.models import MCPConnection, OpenAPIBinding, Source, ToolSpec


@dataclass(frozen=True)
class ToolResult:
    """Parsed result and safe request metadata."""

    content: Any
    status_code: int | None
    latency_ms: float


class LimitedStream(httpx2.AsyncByteStream):
    """Enforce a byte limit while the underlying HTTP client reads a response."""

    def __init__(self, stream: httpx2.AsyncByteStream, limit: int) -> None:
        self.stream = stream
        self.limit = limit
        self.exceeded = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        size = 0
        async for chunk in self.stream:
            size += len(chunk)
            if size > self.limit:
                self.exceeded = True
                raise AgentError("response_too_large", "Upstream response exceeded the byte limit.")
            yield chunk

    async def aclose(self) -> None:
        await self.stream.aclose()


class ObservedTransport(httpx2.AsyncBaseTransport):
    """Keep safe transport error codes across the masked FastMCP boundary."""

    def __init__(self, transport: httpx2.AsyncBaseTransport) -> None:
        self.transport = transport
        self.failure: AgentError | None = None

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        try:
            return await self.transport.handle_async_request(request)
        except httpx2.TimeoutException:
            self.failure = AgentError("tool_timeout", "The upstream connection or request timed out.")
            raise self.failure from None
        except httpx2.RequestError:
            self.failure = AgentError("upstream_unreachable", "Unable to reach the upstream service.")
            raise self.failure from None

    async def aclose(self) -> None:
        await self.transport.aclose()


class Executor:
    """Dispatch schema-validated arguments against an immutable run snapshot."""

    def __init__(
        self, policy: URLPolicy, *, timeout: float = 15, response_limit: int = 2 * 1024**2,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self.policy = policy
        self.timeout = timeout
        self.response_limit = response_limit
        self.transport = transport

    async def invoke(
        self, tool: ToolSpec, source: Source, arguments: dict[str, Any], *, call_id: str | None = None,
    ) -> ToolResult:
        """Call one tool, preserving its method, origin and exact registered route shape."""
        if not tool.model_compatible:
            raise AgentError("policy_denied", "Tool has no safe model schema.")
        validate_arguments(tool.execution_schema, arguments)
        binding = tool.binding
        if not isinstance(binding, OpenAPIBinding):
            if source.mcp_connection is None:
                raise AgentError("invalid_config", "Missing MCP connection settings.")
            return await self._invoke_mcp(
                source.mcp_connection, binding.component_name, arguments,
                schema_hash=tool.schema_hash, call_id=call_id,
            )
        path_template = urlsplit(source.base_url).path.rstrip("/") + binding.path
        parts = re.split(r"\{[^{}]+\}", path_template)
        route = re.compile("[^/]+".join(re.escape(part) for part in parts))
        sent = False
        error = None
        status = None
        upstream_response = None
        limited_stream = None
        transport = ObservedTransport(self.transport or httpx2.AsyncHTTPTransport(trust_env=False))

        async def guard(request: httpx2.Request) -> None:
            nonlocal sent, error
            target = urlsplit(str(request.url))
            if (
                sent or f"{target.scheme}://{target.netloc}" != binding.origin
                or request.method != binding.method or not route.fullmatch(target.path)
                or not _safe_path(target.path)
            ):
                error = AgentError("policy_denied", "Outbound request does not match its registered route.")
                raise error
            if any(header in request.headers for header in ("authorization", "proxy-authorization", "cookie", "x-api-key")):
                error = AgentError("policy_denied", "Unauthorized credentials on an outbound tool request.")
                raise error
            sent = True
            request.headers["Accept-Encoding"] = "identity"

        async def check(response: httpx2.Response) -> None:
            nonlocal status, error, limited_stream, upstream_response
            status = response.status_code
            upstream_response = response
            if not 200 <= status < 300:
                error = AgentError(
                    "upstream_error", f"Upstream returned HTTP {status}.",
                    correctable=binding.method in {"GET", "HEAD"} and status in {400, 404, 422},
                    status_code=status,
                )
            elif response.headers.get("content-encoding", "identity").lower() != "identity":
                error = AgentError("policy_denied", "Upstream used an unsupported content encoding.")
            elif (
                response.headers.get("content-length", "").isdigit()
                and int(response.headers["content-length"]) > self.response_limit
            ) or (response.is_stream_consumed and len(response.content) > self.response_limit):
                error = AgentError("response_too_large", "Upstream response exceeded the byte limit.")
            elif not isinstance(response.stream, httpx2.AsyncByteStream):
                error = AgentError("tool_failed", "Unexpected upstream response stream.")
            if error is not None:
                await response.aclose()
                raise error
            limited_stream = LimitedStream(response.stream, self.response_limit)
            response.stream = limited_stream

        started = perf_counter()
        names = {
            item.binding.operation_id: item.binding.component_name
            for item in source.tools
            if isinstance(item.binding, OpenAPIBinding) and item.binding.operation_id is not None
        }
        try:
            async with asyncio.timeout(self.timeout), self.policy.http_client(
                base_url=source.base_url, transport=transport
            ) as client:
                client.event_hooks["request"].insert(0, guard)
                client.event_hooks["response"].append(check)
                server = openapi_server(source.spec, client, name=source.source_id, names=names)
                async with mcp_tools(server) as available:
                    target = next(item for item in available if item.name == binding.component_name)
                    result = await target.ainvoke({
                        "type": "tool_call", "id": call_id or str(uuid4()),
                        "name": target.name, "args": arguments,
                    })
                    if result.status != "success" or status is None:
                        raise AgentError("tool_failed", "FastMCP could not complete the request.")
                    content = (
                        result.artifact["structured_content"]
                        if result.artifact and "structured_content" in result.artifact
                        else result.content
                    )
                    # FastMCP wraps union/non-object response schemas for the MCP protocol.
                    # Check against the bounded wire body to distinguish it from a real "result" field.
                    if isinstance(content, dict) and set(content) == {"result"} and upstream_response:
                        try:
                            if upstream_response.json() == content["result"]:
                                content = content["result"]
                        except ValueError:
                            pass
                    return ToolResult(content, status, (perf_counter() - started) * 1000)
        except TimeoutError:
            raise AgentError("tool_timeout", "The tool exceeded its time budget.") from None
        except Exception:
            if error is not None:
                raise error from None
            if limited_stream is not None and limited_stream.exceeded:
                raise AgentError("response_too_large", "Upstream response exceeded the byte limit.") from None
            if transport.failure is not None:
                raise transport.failure from None
            raise AgentError("tool_failed", "FastMCP could not complete the request.") from None

    async def _invoke_mcp(
        self, connection: MCPConnection, name: str, arguments: dict[str, Any],
        *, schema_hash: str, call_id: str | None,
    ) -> ToolResult:
        started = perf_counter()
        try:
            async with asyncio.timeout(self.timeout), mcp_tools(native_client(connection, self.policy)) as tools:
                tool = next(item for item in tools if item.name == name)
                if not isinstance(tool.args_schema, dict) or fingerprint(tool.args_schema) != schema_hash:
                    raise AgentError("mcp_schema_changed", "Reimport the MCP source because its tool schema changed.")
                result = await tool.ainvoke({
                    "type": "tool_call", "name": name, "args": arguments, "id": call_id or str(uuid4()),
                })
                if result.status != "success":
                    raise AgentError("mcp_tool_failed", "Native MCP tool reported a failure.")
                content = (
                    result.artifact["structured_content"]
                    if result.artifact and "structured_content" in result.artifact else result.content
                )
                return ToolResult(content, None, (perf_counter() - started) * 1000)
        except TimeoutError:
            raise AgentError("tool_timeout", "Native MCP tool exceeded its time budget.") from None
        except AgentError:
            raise
        except Exception:
            raise AgentError("mcp_tool_failed", "Native MCP tool could not complete the request.") from None


def _safe_path(path: str) -> bool:
    """Reject decoded separators, dot segments or controls inside route segments."""
    for segment in path.split("/"):
        for _ in range(5):
            if segment in {".", ".."} or any(c in "/\\" or ord(c) < 32 or ord(c) == 127 for c in segment):
                return False
            decoded = unquote(segment)
            if decoded == segment:
                break
            segment = decoded
        else:
            return False
    return True

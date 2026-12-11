"""FastMCP's public OpenAPI integration."""

from typing import Any

from fastmcp import FastMCP
from httpx2 import AsyncClient


def openapi_server(
    spec: dict[str, Any], client: AsyncClient, *, name: str, names: dict[str, str] | None = None
) -> FastMCP:
    """Generate an in-process MCP server with an explicit HTTP client."""
    return FastMCP.from_openapi(
        openapi_spec=spec,
        client=client,
        name=name,
        mcp_names=names,
        forward_client_headers=False,
        mask_error_details=True,
    )

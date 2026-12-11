"""Project-owned boundary for LangChain's beta MCP adapter."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastmcp import Client, FastMCP
from langchain.mcp import MCPAdapter
from langchain_core.tools import BaseTool


@asynccontextmanager
async def mcp_tools(server: FastMCP | Client) -> AsyncIterator[list[BaseTool]]:
    """Discover LangChain tools and keep their MCP connection open while in use."""
    async with MCPAdapter(server) as adapter:
        yield await adapter.list_tools()

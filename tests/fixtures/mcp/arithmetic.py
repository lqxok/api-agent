"""Deterministic native MCP server used by stdio integration tests."""

from fastmcp import FastMCP

server = FastMCP("Arithmetic")


@server.tool
def add(left: int, right: int) -> dict[str, int]:
    """Add two integers."""
    return {"sum": left + right}


@server.tool
def multiply(left: int, right: int) -> dict[str, int]:
    """Multiply two integers."""
    return {"product": left * right}


if __name__ == "__main__":
    server.run(transport="stdio", show_banner=False)

"""Catalog records shared by importers, the registry and the executor."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class OpenAPIBinding(BaseModel):
    """Executable identity of one curated OpenAPI operation."""

    model_config = ConfigDict(frozen=True)
    kind: Literal["openapi"] = "openapi"
    component_name: str
    operation_id: str | None = None
    method: str
    path: str
    origin: str


class MCPBinding(BaseModel):
    """Identity of a tool on a trusted native MCP server."""

    model_config = ConfigDict(frozen=True)
    kind: Literal["mcp"] = "mcp"
    component_name: str
    method: Literal["MCP"] = "MCP"
    path: str
    origin: str


@dataclass(frozen=True)
class MCPConnection:
    """Local executable source or fixed remote transport endpoint."""

    script: Path | None = None
    endpoint: str | None = None


class ToolSpec(BaseModel):
    """Stable tool identity and separate execution and provider schemas."""

    model_config = ConfigDict(frozen=True)
    tool_id: str
    name: str
    description: str
    source_id: str
    execution_schema: dict[str, Any]
    model_schema: dict[str, Any]
    schema_hash: str
    binding: OpenAPIBinding | MCPBinding
    tags: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    model_compatible: bool = True

    def function(self) -> dict[str, Any]:
        """Make a model-visible function without leaking execution details."""
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.model_schema,
        }}


@dataclass(frozen=True)
class Source:
    """Validated source and the curated document needed for execution."""

    source_id: str
    document_hash: str
    revision: str
    spec: dict[str, Any]
    base_url: str
    tools: tuple[ToolSpec, ...]
    warnings: tuple[str, ...] = ()
    mcp_connection: MCPConnection | None = None

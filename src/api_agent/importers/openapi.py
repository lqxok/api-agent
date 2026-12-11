"""Prepare allowlisted OpenAPI operations and discover FastMCP tools."""

import hashlib
import json
import re
from copy import deepcopy
from typing import Any
from urllib.parse import unquote, urlsplit

from api_agent.adapters.fastmcp import openapi_server
from api_agent.adapters.mcp import mcp_tools
from api_agent.execution.errors import AgentError
from api_agent.execution.security import URLPolicy
from api_agent.execution.validation import normalize_schema
from api_agent.registry.models import OpenAPIBinding, Source, ToolSpec

METHODS = {"get", "head", "post", "put", "patch", "delete", "options"}
PROTECTED_HEADERS = {
    "authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key",
    "host", "content-length", "transfer-encoding", "connection", "upgrade", "te",
}


def fingerprint(value: Any) -> str:
    """Hash a JSON-compatible value using stable object key ordering."""
    data = json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _verify_refs(document: dict[str, Any]) -> None:
    stack = [document]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("$ref", "$dynamicRef", "$recursiveRef") and (
                    not isinstance(value, str) or not value.startswith("#/")
                ):
                    raise AgentError("external_ref", "Only same-document JSON Pointer references are supported.")
                if key in ("$id", "$dynamicRef", "$recursiveRef"):
                    raise AgentError("unsupported_schema", "Schema resource rebasing is unsupported.")
                stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)


def _local_parameter(item: dict, spec: dict) -> dict:
    visited = set()
    try:
        while "$ref" in item:
            ref = item["$ref"]
            if ref in visited:
                raise ValueError()
            visited.add(ref)
            item = spec
            for segment in ref[2:].split("/"):
                item = item[segment.replace("~1", "/").replace("~0", "~")]
        if not isinstance(item, dict):
            raise ValueError()
        return item
    except (ValueError, TypeError, KeyError):
        raise AgentError("invalid_spec", "An OpenAPI parameter reference is invalid.") from None


def _safe_parameters(parameters: list[dict], spec: dict) -> list[dict]:
    if not isinstance(parameters, list) or not all(isinstance(item, dict) for item in parameters):
        raise AgentError("invalid_spec", "OpenAPI parameters must be a list of objects.")
    safe = []
    for parameter in parameters:
        param = _local_parameter(parameter, spec)
        location = param.get("in")
        name = str(param.get("name", "")).lower()
        if location == "header" and (
            name in PROTECTED_HEADERS or name.endswith(("-key", "-token"))
        ):
            raise AgentError("policy_denied", "Operation exposes a protected request header.")
        if location == "query" and name.replace("_", "").replace("-", "") in {
            "apikey", "accesstoken", "token",
        }:
            if param.get("required"):
                raise AgentError("policy_denied", "Operation requires a credential query parameter.")
            # Some public APIs document an optional commercial key for the same operation.
            continue
        safe.append(parameter)
    return safe


async def prepare_source(
    document: dict[str, Any],
    source_id: str,
    policy: URLPolicy,
    *,
    base_url: str | None = None,
    include: set[str] | None = None,
    exclude: set[str] | None = None,
    tags: set[str] | None = None,
    allow_writes: bool = False,
) -> Source:
    """Validate and curate a single-origin spec without executing its operations."""
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,23}", source_id):
        raise AgentError("invalid_source", "Source ID must be a lowercase name of at most 24 characters.")
    if not re.fullmatch(r"3\.[01]\.\d+", str(document.get("openapi", ""))):
        raise AgentError("unsupported_version", "OpenAPI 3.0 and 3.1 are supported.")
    _verify_refs(document)
    try:
        document_hash = fingerprint(document)
        paths = document["paths"]
        if not isinstance(paths, dict):
            raise TypeError()
        if base_url is None:
            base_url = document["servers"][0]["url"]
        if not isinstance(base_url, str) or "{" in base_url or "}" in base_url:
            raise ValueError()
        parsed = urlsplit(base_url)
        if parsed.query or parsed.fragment or any(part in (".", "..") for part in unquote(parsed.path).split("/")):
            raise ValueError()
    except (IndexError, KeyError, ValueError, TypeError):
        raise AgentError("invalid_spec", "The spec needs paths and a concrete, query-free base URL.") from None
    origin = await policy.check(base_url)
    base_url = base_url.rstrip("/")
    if allow_writes and origin not in policy.test_origins:
        raise AgentError("policy_denied", "Write operations are enabled only for approved local test servers.")

    curated = {key: deepcopy(value) for key, value in document.items() if key != "paths"}
    curated["paths"] = {}
    curated["servers"] = [{"url": base_url}]
    names: dict[str, str] = {}
    bindings: dict[str, tuple[OpenAPIBinding, tuple[str, ...]]] = {}
    seen_operations = set()
    for path, item in paths.items():
        if (
            not isinstance(path, str) or not path.startswith("/") or path.startswith("//")
            or "\\" in path or "?" in path or "#" in path
            or any(part in (".", "..") for part in unquote(path).split("/"))
            or not isinstance(item, dict) or "$ref" in item
        ):
            raise AgentError("invalid_spec", "Invalid or unsupported OpenAPI path item.")
        path_parameters = item.get("parameters", [])
        selected: dict[str, Any] = {}
        for method in sorted(METHODS & item.keys()):
            operation = item[method]
            if not isinstance(operation, dict):
                raise AgentError("invalid_spec", "OpenAPI operation must be an object.")
            operation_id = operation.get("operationId") or f"{method}_{path}"
            if not isinstance(operation_id, str):
                raise AgentError("invalid_spec", "OpenAPI operationId must be a string.")
            operation_tags = tuple(operation.get("tags") or ())
            if include is not None and operation_id not in include or operation_id in (exclude or ()):
                continue
            if tags is not None and not tags.intersection(operation_tags):
                continue
            if method not in {"get", "head"} and not allow_writes:
                continue
            safe_path_parameters = _safe_parameters(path_parameters, document)
            safe_operation_parameters = _safe_parameters(operation.get("parameters", []), document)
            # Match FastMCP's slug alphabet while retaining the original ID for filtering.
            component = re.sub(r"[^a-z0-9]+", "_", operation_id.lower()).strip("_") or method
            if len(component) > 37:
                component = f"{component[:28]}_{fingerprint(operation_id)[:8]}"
            if operation_id in seen_operations or component in bindings:
                raise AgentError("tool_collision", "OpenAPI operation names collide.")
            seen_operations.add(operation_id)
            names[operation_id] = component
            bindings[component] = (
                OpenAPIBinding(
                    component_name=component, operation_id=operation_id, method=method.upper(),
                    path=path, origin=origin,
                ),
                operation_tags,
            )
            operation = deepcopy(operation)
            operation["operationId"] = operation_id
            operation.pop("servers", None)
            operation["parameters"] = deepcopy(safe_operation_parameters)
            selected[method] = operation
        if selected:
            if safe_path_parameters:
                selected["parameters"] = deepcopy(safe_path_parameters)
            curated["paths"][path] = selected
    if include is not None and seen_operations != include - (exclude or set()):
        raise AgentError("invalid_filter", "At least one selected operation is missing or disallowed.")
    if not bindings or len(bindings) > 128:
        raise AgentError("tool_limit", "Select between 1 and 128 supported operations per source.")

    discovered = []
    async with policy.http_client(base_url=base_url) as client:
        try:
            server = openapi_server(curated, client, name=source_id, names=names)
            async with mcp_tools(server) as entries:
                for entry in entries:
                    execution = entry.args_schema
                    if entry.name not in bindings or not isinstance(execution, dict):
                        raise ValueError()
                    binding, operation_tags = bindings[entry.name]
                    model, warnings, compatible = normalize_schema(execution)
                    discovered.append(ToolSpec(
                        tool_id=f"{source_id}:{entry.name}",
                        name=f"{source_id}_{entry.name}", source_id=source_id,
                        description=entry.description[:1200],
                        execution_schema=execution, model_schema=model, schema_hash=fingerprint(execution),
                        binding=binding, tags=operation_tags, warnings=warnings, model_compatible=compatible,
                    ))
        except Exception:
            raise AgentError("invalid_spec", "FastMCP could not convert the selected operations.") from None
    if len(discovered) != len(bindings):
        raise AgentError("invalid_spec", "FastMCP did not expose all selected operations.")
    return Source(
        source_id, document_hash, fingerprint({"spec": curated, "names": names}),
        curated, base_url, tuple(sorted(discovered, key=lambda tool: tool.name)),
    )

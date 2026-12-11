"""Convert the supported Swagger 2.0 subset into OpenAPI 3.0."""

from copy import deepcopy
from typing import Any

from api_agent.execution.errors import AgentError

HTTP = frozenset({"get", "put", "post", "delete", "options", "head", "patch"})
REF_PREFIXES = {
    "#/definitions/": "#/components/schemas/",
    "#/parameters/": "#/components/parameters/",
    "#/responses/": "#/components/responses/",
}
PARAMETER_SCHEMA_KEYS = (
    "type", "format", "items", "default", "enum", "minimum", "maximum", "exclusiveMinimum",
    "exclusiveMaximum", "minLength", "maxLength", "pattern", "minItems", "maxItems", "uniqueItems",
)


def _unsupported(message: str) -> AgentError:
    return AgentError("unsupported_swagger", message)


def _local(parameter: dict, catalog: dict) -> dict:
    seen = set()
    while "$ref" in parameter:
        ref = parameter["$ref"]
        if not isinstance(ref, str) or not ref.startswith("#/parameters/") or ref in seen:
            raise _unsupported("Only acyclic, same-document Swagger parameter references are supported.")
        seen.add(ref)
        key = ref.removeprefix("#/parameters/").replace("~1", "/").replace("~0", "~")
        if key not in catalog:
            raise _unsupported("Swagger parameter reference was not found.")
        parameter = catalog[key]
    return parameter


def _parameter(parameter: dict) -> dict:
    location = parameter.get("in")
    if location not in {"path", "query", "header"} or parameter.get("type") == "file":
        raise _unsupported("Swagger formData, file and non-HTTP parameter locations are unsupported.")
    collection = parameter.get("collectionFormat", "csv")
    output = {
        key: parameter[key] for key in ("name", "in", "description", "required") if key in parameter
    }
    output["schema"] = {key: parameter[key] for key in PARAMETER_SCHEMA_KEYS if key in parameter}
    if parameter.get("type") == "array":
        if collection not in ("csv", "multi") or collection == "multi" and location != "query":
            raise _unsupported("Swagger arrays support csv and query-only multi serialization.")
        output.update(
            style="form" if location == "query" else "simple",
            explode=collection == "multi",
        )
    return output


def _media_type(values: list[str]) -> str:
    if "application/json" not in values:
        raise _unsupported("Swagger request and response bodies require application/json.")
    return "application/json"


def _response(response: dict, produces: list[str]) -> dict:
    if "$ref" in response:
        return {"$ref": response["$ref"]}
    result = {"description": response.get("description") or "Response"}
    if "schema" in response:
        result["content"] = {_media_type(produces): {"schema": response["schema"]}}
    return result


def _rewrite_schema(node: Any) -> Any:
    if isinstance(node, list):
        return [_rewrite_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    output = {}
    for key, value in node.items():
        if key == "$ref" and isinstance(value, str):
            for old, new in REF_PREFIXES.items():
                if value.startswith(old):
                    value = new + value.removeprefix(old)
                    break
        if key == "x-nullable":
            key = "nullable"
        output[key] = _rewrite_schema(value)
    return output


def convert_swagger2(document: dict[str, Any]) -> dict[str, Any]:
    """Convert HTTP parameters, JSON bodies, responses and local schema references."""
    if document.get("swagger") != "2.0":
        raise _unsupported("Expected a Swagger 2.0 document.")
    try:
        original = deepcopy(document)
        globals_ = original.get("parameters", {})
        produces = original.get("produces", ["application/json"])
        result = {"openapi": "3.0.3", "info": original["info"], "paths": {}, "components": {
            "schemas": original.get("definitions", {}),
            "responses": {
                key: _response(value, produces) for key, value in original.get("responses", {}).items()
            },
        }}
        if "host" in original:
            host, path = original["host"], original.get("basePath", "")
            if any(char in host for char in "/?#@\\") or path and not path.startswith("/"):
                raise _unsupported("Swagger host and basePath must define one concrete origin.")
            schemes = original.get("schemes") or ["https"]
            scheme = "https" if "https" in schemes else schemes[0]
            if scheme not in ("http", "https"):
                raise _unsupported("Only HTTP Swagger schemes are supported.")
            result["servers"] = [{"url": f"{scheme}://{host}{path}"}]
        security = {}
        for name, item in original.get("securityDefinitions", {}).items():
            if item.get("type") == "basic":
                security[name] = {"type": "http", "scheme": "basic"}
            elif item.get("type") == "apiKey" and item.get("in") in ("header", "query"):
                security[name] = {key: item[key] for key in ("type", "in", "name")}
            else:
                raise _unsupported("Swagger authentication metadata supports basic and apiKey only.")
        if security:
            result["components"]["securitySchemes"] = security
        if "security" in original:
            result["security"] = original["security"]
        for path, path_item in original["paths"].items():
            if "$ref" in path_item:
                raise _unsupported("Swagger path-item references are unsupported.")
            methods = result["paths"][path] = {}
            for method in sorted(HTTP.intersection(path_item)):
                operation = path_item[method]
                if "schemes" in operation:
                    raise _unsupported("Swagger per-operation schemes are unsupported.")
                merged = {}
                for raw in [*path_item.get("parameters", []), *operation.get("parameters", [])]:
                    param = _local(raw, globals_)
                    merged[param["in"], param["name"]] = param
                body = [param for (location, _), param in merged.items() if location == "body"]
                if len(body) > 1:
                    raise _unsupported("Swagger operations support one JSON body parameter.")
                converted = {
                    key: operation[key] for key in (
                        "operationId", "summary", "description", "tags", "security", "deprecated",
                    ) if key in operation
                }
                converted["parameters"] = [
                    _parameter(param) for (location, _), param in merged.items() if location != "body"
                ]
                if body:
                    item = body[0]
                    content_type = _media_type(operation.get("consumes", original.get("consumes", ["application/json"])))
                    converted["requestBody"] = {"required": item.get("required", False), "content": {
                        content_type: {"schema": item["schema"]},
                    }}
                converted["responses"] = {
                    str(key): _response(value, operation.get("produces", produces))
                    for key, value in operation["responses"].items()
                }
                methods[method] = converted
        return _rewrite_schema(result)
    except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
        raise AgentError("invalid_spec", "Malformed Swagger 2.0 specification.") from None

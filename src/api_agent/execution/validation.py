"""Project-owned JSON Schema projection and pre-execution validation."""

from copy import deepcopy
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError

from api_agent.execution.errors import AgentError

MODEL_KEYS = frozenset({
    "type", "description", "properties", "required", "additionalProperties", "items",
    "enum", "const", "default", "anyOf", "oneOf", "allOf", "minimum", "maximum",
    "minLength", "maxLength", "minItems", "maxItems", "pattern",
})


def normalize_schema(schema: dict[str, Any]) -> tuple[dict[str, Any], tuple[str, ...], bool]:
    """Project a full schema to a bounded model schema, keeping field names and requirements."""
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError:
        return {}, ("invalid execution schema",), False
    warnings: set[str] = set()
    remaining = 2000

    def project(node: Any, trail: frozenset[str]) -> Any:
        nonlocal remaining
        remaining -= 1
        if remaining < 0:
            raise ValueError("schema expansion exceeds the budget")
        if isinstance(node, bool):
            return node
        output = {}
        for key, value in node.items():
            if key in ("$defs", "definitions", "$schema"):
                continue
            if key == "$ref":
                if not value.startswith("#/") or value in trail or len(trail) >= 24:
                    raise ValueError("unresolved or recursive schema reference")
                target = schema
                for segment in value[2:].split("/"):
                    target = target[segment.replace("~1", "/").replace("~0", "~")]
                output.setdefault("allOf", []).append(project(target, trail | {value}))
            elif key not in MODEL_KEYS:
                warnings.add(f"model schema omitted {key}")
            elif key == "properties":
                output[key] = {name: project(sub, trail) for name, sub in value.items()}
            elif key in ("items", "additionalProperties"):
                output[key] = project(value, trail)
            elif key in ("anyOf", "oneOf", "allOf"):
                output.setdefault(key, []).extend(project(sub, trail) for sub in value)
            else:
                output[key] = deepcopy(value)
        return output

    try:
        model = project(schema, frozenset())
        if model.get("type") != "object":
            raise ValueError("model tool schema must describe an object")
    except (ValueError, KeyError, TypeError, RecursionError):
        return {}, ("schema cannot be safely projected",), False
    return model, tuple(sorted(warnings)), True


def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> None:
    """Reject invalid arguments with safe, concise field-level hints."""
    if not isinstance(arguments, dict):
        raise AgentError("validation_failed", "Arguments must be a JSON object.", correctable=True)
    declared = schema.get("properties")
    if (
        isinstance(declared, dict)
        and not {"additionalProperties", "patternProperties", "$ref", "allOf", "oneOf", "anyOf"}.intersection(schema)
        and arguments.keys() - declared.keys()
    ):
        raise AgentError("validation_failed", "Arguments include undeclared fields.", correctable=True)
    error = next(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(arguments), None)
    if error is None:
        return
    path = ".".join(str(segment)[:50] for segment in error.absolute_path) or "arguments"
    if error.validator == "required":
        missing = [field for field in error.validator_value if field not in error.instance]
        hint = "missing required fields: " + ", ".join(str(field)[:50] for field in missing[:4])
    else:
        hint = f"violates the {error.validator} constraint"
    raise AgentError("validation_failed", f"{path}: {hint}.", correctable=True)

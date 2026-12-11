import pytest

from api_agent.execution.errors import AgentError
from api_agent.execution.validation import normalize_schema, validate_arguments


def test_model_schema_retains_required_constraints_and_does_not_mutate_execution_schema():
    schema = {
        "type": "object", "required": ["id"], "additionalProperties": False,
        "$defs": {"Identifier": {"type": "string", "minLength": 2, "format": "uuid"}},
        "properties": {"id": {"$ref": "#/$defs/Identifier"}},
    }
    projection, warnings, compatible = normalize_schema(schema)
    assert compatible and projection["required"] == ["id"]
    assert projection["properties"]["id"] == {"allOf": [{"type": "string", "minLength": 2}]}
    assert projection["additionalProperties"] is False
    assert warnings == ("model schema omitted format",)
    assert schema["properties"]["id"] == {"$ref": "#/$defs/Identifier"}
    validate_arguments(schema, {"id": "ok"})
    with pytest.raises(AgentError, match="missing required fields: id"):
        validate_arguments(schema, {})
    with pytest.raises(AgentError, match="minLength"):
        validate_arguments(schema, {"id": "a"})


def test_recursive_models_are_not_exposed():
    schema = {"type": "object", "properties": {"recursion": {"$ref": "#/properties/recursion"}}}
    assert normalize_schema(schema)[2] is False

from dataclasses import replace

import pytest

from api_agent.execution.errors import AgentError
from api_agent.registry.models import OpenAPIBinding, Source, ToolSpec
from api_agent.registry.registry import Registry


def make_source(source_id, name="source_get"):
    tool = ToolSpec(
        tool_id=f"{source_id}:get", name=name, source_id=source_id, description="Example",
        execution_schema={"type": "object"}, model_schema={"type": "object"}, schema_hash="hash",
        binding=OpenAPIBinding(component_name="get", method="GET", origin="https://example.org", path="/"),
    )
    return Source(source_id, "hash", "revision", {}, "https://example.org", (tool,))


def test_registration_is_idempotent_and_failed_replacement_is_atomic():
    registry = Registry()
    source = make_source("first")
    assert registry.register(source)
    assert not registry.register(source)
    second = make_source("second", "other_get")
    assert registry.register(second)
    collision = replace(make_source("second"), revision="changed")
    with pytest.raises(AgentError, match="collide"):
        registry.register(collision)
    assert set(registry.snapshot()) == {"source_get", "other_get"}


def test_snapshot_does_not_share_nested_catalog_state():
    registry = Registry(max_tools=1)
    registry.register(make_source("first"))
    snapshot = registry.snapshot()
    snapshot["source_get"][0].model_schema["type"] = "array"
    assert registry.snapshot()["source_get"][0].model_schema["type"] == "object"
    with pytest.raises(AgentError, match="too many"):
        registry.register(make_source("second", "new_get"))
    assert registry.remove("first")
    assert set(snapshot) == {"source_get"}
    assert not registry.snapshot()

import json
from pathlib import Path

import pytest

from api_agent.execution.errors import AgentError
from api_agent.execution.security import URLPolicy
from api_agent.importers.openapi import prepare_source

BASE = "http://127.0.0.1:8001"
POLICY = URLPolicy(test_origins=frozenset({BASE}))


def fixture_spec():
    path = Path(__file__).parents[1] / "fixtures" / "openapi" / "smoke.json"
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["servers"][0]["url"] = BASE
    return spec


@pytest.mark.asyncio
@pytest.mark.parametrize("version", ["3.0.3", "3.1.0"])
async def test_openapi_discovery_is_stable(version):
    spec = fixture_spec()
    spec["openapi"] = version
    source = await prepare_source(spec, "catalog", POLICY, include={"get_item"})
    (tool,) = source.tools
    assert tool.name == "catalog_get_item"
    assert tool.binding.path == "/items/{item_id}"
    assert tool.execution_schema["required"] == tool.model_schema["required"] == ["item_id"]
    assert (await prepare_source(spec, "catalog", POLICY)).revision == source.revision


@pytest.mark.asyncio
async def test_rejects_external_refs_and_protected_headers():
    spec = fixture_spec()
    op = spec["paths"]["/items/{item_id}"]["get"]
    op["parameters"].append({"$ref": "https://bad.example/schema"})
    with pytest.raises(AgentError, match="same-document"):
        await prepare_source(spec, "catalog", POLICY)
    op["parameters"][-1] = {"name": "Authorization", "in": "header", "schema": {"type": "string"}}
    with pytest.raises(AgentError, match="protected request header"):
        await prepare_source(spec, "catalog", POLICY)


@pytest.mark.asyncio
async def test_unsupported_version_and_missing_filter_are_rejected():
    with pytest.raises(AgentError, match="3.0 and 3.1"):
        await prepare_source({"swagger": "2.0"}, "catalog", POLICY)
    with pytest.raises(AgentError, match="missing or disallowed"):
        await prepare_source(fixture_spec(), "catalog", POLICY, include={"missing"})


@pytest.mark.asyncio
async def test_optional_commercial_key_is_never_a_model_argument():
    spec = fixture_spec()
    op = spec["paths"]["/items/{item_id}"]["get"]
    key = {"name": "apikey", "in": "query", "schema": {"type": "string"}}
    op["parameters"].append(key)
    source = await prepare_source(spec, "catalog", POLICY)
    assert "apikey" not in source.tools[0].execution_schema["properties"]
    assert "apikey" not in source.tools[0].model_schema["properties"]
    key["required"] = True
    with pytest.raises(AgentError, match="credential query"):
        await prepare_source(spec, "catalog", POLICY)


@pytest.mark.asyncio
async def test_qualified_operation_id_matches_fastmcp_slug():
    spec = fixture_spec()
    spec["paths"]["/items/{item_id}"]["get"]["operationId"] = "items/Get-by-ID"
    source = await prepare_source(spec, "catalog", POLICY, include={"items/Get-by-ID"})
    assert source.tools[0].name == "catalog_items_get_by_id"
    assert source.tools[0].binding.operation_id == "items/Get-by-ID"

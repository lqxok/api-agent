import json

import httpx2
import pytest

from api_agent.execution.errors import AgentError
from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.importers.source import prepare_document
from api_agent.importers.swagger2 import convert_swagger2


def swagger_spec():
    return {
        "swagger": "2.0", "info": {"title": "Legacy", "version": "1"},
        "host": "127.0.0.1:8766", "basePath": "/legacy", "schemes": ["http"],
        "consumes": ["application/json"], "produces": ["application/json"],
        "definitions": {"Entry": {"type": "object", "required": ["count"],
                                  "properties": {"count": {"type": "integer"}}}},
        "parameters": {"payload": {"in": "body", "name": "payload", "required": True,
                                   "schema": {"$ref": "#/definitions/Entry"}}},
        "paths": {"/users/{id}": {"post": {
            "operationId": "create_user",
            "parameters": [
                {"in": "path", "name": "id", "type": "string", "required": True},
                {"in": "header", "name": "X-Trace", "type": "string"},
                {"in": "query", "name": "tags", "type": "array", "items": {"type": "string"},
                 "collectionFormat": "multi"},
                {"$ref": "#/parameters/payload"},
            ],
            "responses": {"200": {"description": "Created", "schema": {
                "type": "object", "properties": {"ok": {"type": "boolean"}},
            }}},
        }}},
    }


def test_swagger_detects_unsupported_multipart_explicitly():
    spec = swagger_spec()
    spec["paths"]["/users/{id}"]["post"]["parameters"].append(
        {"in": "formData", "name": "photo", "type": "file"},
    )
    with pytest.raises(AgentError, match="formData") as error:
        convert_swagger2(spec)
    assert error.value.code == "unsupported_swagger"


@pytest.mark.asyncio
async def test_swagger_translation_executes_via_existing_http_adapter():
    base = "http://127.0.0.1:8766"
    policy = URLPolicy(test_origins=frozenset({base}))
    source = await prepare_document(swagger_spec(), "legacy", policy, allow_writes=True)
    assert source.base_url == base + "/legacy"
    assert source.warnings
    (tool,) = source.tools
    requests = []

    def upstream(request):
        requests.append(request)
        return httpx2.Response(200, json={"ok": True})

    result = await Executor(policy, transport=httpx2.MockTransport(upstream)).invoke(
        tool, source, {"id": "beatrice", "count": 4, "X-Trace": "case-1", "tags": ["a", "b"]},
    )
    (request,) = requests
    assert request.url.path == "/legacy/users/beatrice"
    assert request.url.params.get_list("tags") == ["a", "b"]
    assert request.headers["X-Trace"] == "case-1"
    assert json.loads(request.content) == {"count": 4}
    assert result.content == {"ok": True}

import json

import httpx2
import pytest
from langchain_core.messages import AIMessage, ToolMessage

from api_agent.api.app import make_app
from api_agent.config import Settings
from api_agent.registry.registry import Registry


@pytest.mark.asyncio
async def test_workbench_import_run_and_trace(tmp_path, two_service_chain):
    register, executor, lookup_id = two_service_chain
    registry = Registry()
    await register(registry)
    sources = {source.source_id: source for source in registry.sources()}
    base = sources["directory"].base_url
    registry.remove("directory")

    class Model:
        def bind_tools(self, tools):
            assert {item["function"]["name"] for item in tools} == {"new_get_current_id"}
            return self

        async def ainvoke(self, messages):
            if isinstance(messages[-1], ToolMessage):
                assert json.loads(messages[-1].content)["lookup_id"] == lookup_id
                return AIMessage(content="Found the **ID**.\n\n`synthetic-workbench-credential`")
            return AIMessage(content="", tool_calls=[{"id": "first", "name": "new_get_current_id", "args": {}}])

    app = make_app(
        registry, executor.policy, trace_dir=tmp_path,
        settings=Settings(_env_file=None, deepseek_api_key="synthetic-workbench-credential"),
        model=Model(), executor=executor,
    )
    origin = "http://127.0.0.1:8765"
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=origin) as browser:
        page = await browser.get("/")
        assert page.status_code == 200 and "API Workbench" in page.text
        assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
        assert (await browser.get("/static/app.js")).status_code == 200
        assert (await browser.get("/health")).json()["model_configured"] is True
        upload = {"id": "new", "document": json.dumps(sources["directory"].spec), "base_url": base}
        outside = await browser.post("/api/sources/import", json=upload, headers={"Origin": "http://evil.test"})
        assert outside.status_code == 403
        imported = await browser.post("/api/sources/import", json=upload, headers={"Origin": origin})
        assert imported.status_code == 200 and imported.json()["changed"]
        assert "new_get_current_id" in {entry["name"] for entry in (await browser.get("/api/tools")).json()}
        run_response = await browser.post("/api/runs", json={"task": "Find the ID.", "sources": ["new"]})
        result = run_response.json()
        assert result["termination"] == "completed"
        assert result["answer"].startswith("Found the **ID**.")
        assert "<strong>ID</strong>" in result["answer_html"]
        assert "<code>" in result["answer_html"]
        assert "synthetic-workbench-credential" not in run_response.text
        assert run_response.headers["Cache-Control"] == "no-store"
        response = await browser.get(f"/api/runs/{result['run_id']}/trace")
        assert response.status_code == 200
        assert response.json()[-1]["termination"] == "completed"
        assert (await browser.get("/api/runs/invalid-id/trace")).status_code == 404
        assert (await browser.get("/", headers={"Host": "outside.test"})).status_code == 400

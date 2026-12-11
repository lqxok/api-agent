import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.importers.loader import load_spec
from api_agent.importers.openapi import prepare_source
from api_agent.registry.registry import Registry


def test_dynamic_registry_executes_new_tool_over_real_loopback_http(tmp_path):
    observed = []

    class Service(BaseHTTPRequestHandler):
        def do_GET(self):
            observed.append(self.path)
            result = json.dumps({"route": self.path}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Service) as service:
        worker = Thread(target=service.serve_forever, daemon=True)
        worker.start()
        base = f"http://127.0.0.1:{service.server_port}"
        policy = URLPolicy(test_origins=frozenset({base}))
        registry = Registry()
        executor = Executor(policy)

        async def run():
            for name in ("original", "newly_added"):
                spec = {
                    "openapi": "3.0.3", "info": {"title": name, "version": "1"},
                    "servers": [{"url": base}],
                    "paths": {f"/{name}": {"get": {
                        "operationId": "get_value",
                        "responses": {"200": {"description": "Value", "content": {"application/json":
                            {"schema": {"type": "object", "properties": {"route": {"type": "string"}}}}
                        }}},
                    }}},
                }
                spec_path = tmp_path / f"{name}.json"
                spec_path.write_text(json.dumps(spec), encoding="utf-8")
                document = await load_spec(spec_path, policy, root=tmp_path)
                registry.register(await prepare_source(document, name, policy))
                snapshot = registry.snapshot()
                if name == "original":
                    assert "newly_added_get_value" not in snapshot
                tool, source = snapshot[f"{name}_get_value"]
                assert (await executor.invoke(tool, source, {})).content == {"route": f"/{name}"}

        try:
            asyncio.run(run())
        finally:
            service.shutdown()
            worker.join()
    assert observed == ["/original", "/newly_added"]

import json
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import token_hex
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest

from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.importers.openapi import prepare_source
from api_agent.registry.registry import Registry


@contextmanager
def _service(get_result):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status, result = get_result(self.path)
            payload = json.dumps(result).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def _spec(title, path, operation_id, description, properties, parameters=()):
    return {
        "openapi": "3.0.3", "info": {"title": title, "version": "1"},
        "paths": {path: {"get": {
            "operationId": operation_id, "description": description, "parameters": list(parameters),
            "responses": {"200": {"description": "Result", "content": {"application/json": {"schema": {
                "type": "object", "properties": properties, "required": list(properties),
            }}}}},
        }}},
    }


@pytest.fixture
def two_service_chain():
    """Provide two actual HTTP servers and a dynamic, run-specific correlation value."""
    lookup_id = token_hex(5)

    def check(url):
        query = parse_qs(urlsplit(url).query)
        return (200, {"verified": True}) if query.get("lookup_id") == [lookup_id] else (422, {})

    with ExitStack() as stack:
        directory = stack.enter_context(_service(lambda _: (200, {"lookup_id": lookup_id})))
        verifier = stack.enter_context(_service(check))
        policy = URLPolicy(test_origins=frozenset({directory, verifier}))

        async def register(registry: Registry):
            discovery = _spec(
                "Directory", "/current", "get_current_id",
                "Retrieve the current lookup ID from the directory.",
                {"lookup_id": {"type": "string"}},
            )
            verification = _spec(
                "Verifier", "/verify", "verify_id", "Verify an ID obtained from the directory.",
                {"verified": {"type": "boolean"}},
                [{"name": "lookup_id", "in": "query", "required": True, "schema": {"type": "string"}}],
            )
            registry.register(await prepare_source(discovery, "directory", policy, base_url=directory))
            registry.register(await prepare_source(verification, "verifier", policy, base_url=verifier))

        yield register, Executor(policy), lookup_id

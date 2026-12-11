"""Same-origin workbench for one local operator."""

import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from api_agent.adapters.deepseek import deepseek_model
from api_agent.agent.graph import Agent, ToolModel
from api_agent.api.markdown import render_answer
from api_agent.config import Settings
from api_agent.execution.errors import AgentError
from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.importers.loader import parse_spec
from api_agent.importers.source import prepare_document
from api_agent.observability.redaction import redact
from api_agent.observability.trace import TraceWriter, read_trace
from api_agent.registry.registry import Registry

STATIC = Path(__file__).with_name("static")


async def _body(request: Request, limit: int) -> dict:
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise AgentError("invalid_request", "Send application/json.")
    if (
        request.headers.get("origin") not in (None, f"http://{request.headers.get('host')}")
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise AgentError("policy_denied", "Requests must originate from the local workbench.")
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > limit:
            raise AgentError("spec_too_large", "Request exceeds the upload limit.")
        payload.extend(chunk)
    try:
        body = json.loads(payload)
    except (ValueError, RecursionError):
        raise AgentError("invalid_request", "Request is not valid JSON.") from None
    if not isinstance(body, dict):
        raise AgentError("invalid_request", "Request must be a JSON object.")
    return body


def make_app(
    registry: Registry, policy: URLPolicy, *, trace_dir: Path,
    settings: Settings | None = None, model: ToolModel | None = None, executor: Executor | None = None,
) -> Starlette:
    """Serve the workbench and its bounded API on a single loopback origin."""
    settings = settings or Settings()
    secrets = (settings.deepseek_api_key.get_secret_value(),) if settings.deepseek_api_key else ()
    trace = TraceWriter(trace_dir, secrets=secrets)
    executor = executor or Executor(policy)
    run_slot = asyncio.Semaphore(1)

    async def index(_: Request) -> Response:
        return FileResponse(STATIC / "index.html", headers={
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        })

    async def health(_: Request) -> Response:
        return JSONResponse({"model_configured": bool(model or (settings.deepseek_api_key and settings.deepseek_model))})

    async def sources(_: Request) -> Response:
        return JSONResponse([{
            "id": source.source_id, "sha256": source.document_hash, "tool_count": len(source.tools),
            "warnings": source.warnings,
            "source_type": "mcp" if source.mcp_connection else "openapi",
        } for source in registry.sources()])

    async def tools(_: Request) -> Response:
        return JSONResponse(redact([{
            "name": item.name, "source": item.source_id, "description": item.description,
            "parameters": item.model_schema, "compatible": item.model_compatible,
        } for source in registry.sources() for item in source.tools], secrets=secrets))

    async def import_source(request: Request) -> Response:
        body = await _body(request, 12 * 1024**2)
        source_id, document, base_url = (body.get(key) for key in ("id", "document", "base_url"))
        if not isinstance(source_id, str) or not isinstance(document, str):
            raise AgentError("invalid_request", "Select a source ID and a local YAML or JSON file.")
        if base_url is not None and not isinstance(base_url, str):
            raise AgentError("invalid_request", "Base URL must be text.")
        try:
            raw = document.encode("utf-8")
        except UnicodeError:
            raise AgentError("invalid_spec", "Specification contains invalid Unicode.") from None
        if len(raw) > 10 * 1024**2:
            raise AgentError("spec_too_large", "Specification exceeds the upload limit.")
        include = body.get("include")
        if include is not None and (
            not isinstance(include, list) or not all(isinstance(item, str) for item in include)
        ):
            raise AgentError("invalid_request", "Expected a list of operation IDs.")
        imported = await prepare_document(
            await asyncio.to_thread(parse_spec, raw), source_id, policy,
            base_url=base_url or None, include=set(include) if include is not None else None,
        )
        changed = registry.register(imported)
        return JSONResponse({
            "id": source_id, "tool_count": len(imported.tools), "changed": changed,
            "warnings": imported.warnings,
        })

    async def run(request: Request) -> Response:
        body = await _body(request, 20_000)
        task, selected = body.get("task"), body.get("sources")
        if not isinstance(task, str) or selected is not None and (
            not isinstance(selected, list) or not all(isinstance(item, str) for item in selected)
        ):
            raise AgentError("invalid_request", "Expected a task and optional source IDs.")
        if run_slot.locked():
            return JSONResponse({"error": "run_busy", "message": "Wait for the current task to finish."}, status_code=409)
        if model is None and not (settings.deepseek_api_key and settings.deepseek_model):
            raise AgentError("model_unconfigured", "Configure DEEPSEEK_API_KEY and DEEPSEEK_MODEL in .env.")
        async with run_slot:
            agent = Agent(registry, executor, model or deepseek_model(settings), trace=trace)
            result = await agent.run(task, source_ids=set(selected) if selected else None)
        payload = redact(asdict(result), secrets=secrets)
        payload["answer_html"] = await asyncio.to_thread(render_answer, payload["answer"])
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})

    async def events(request: Request) -> Response:
        try:
            path = trace.path_for(request.path_params["id"])
            items = await asyncio.to_thread(read_trace, path)
        except (ValueError, OSError):
            return JSONResponse({"error": "trace_unavailable", "message": "No trace for this run."}, status_code=404)
        return JSONResponse(items, headers={"Cache-Control": "no-store"})

    async def handle_error(_: Request, error: AgentError) -> Response:
        status = 403 if error.code == "policy_denied" else 413 if error.code == "spec_too_large" else 400
        return JSONResponse(
            {"error": error.code, "message": redact(str(error), secrets=secrets)}, status_code=status,
        )

    return Starlette(
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])],
        exception_handlers={AgentError: handle_error},
        routes=[
            Route("/", index), Route("/health", health), Route("/api/sources", sources),
            Route("/api/tools", tools), Route("/api/sources/import", import_source, methods=["POST"]),
            Route("/api/runs", run, methods=["POST"]), Route("/api/runs/{id}/trace", events),
            Mount("/static", StaticFiles(directory=STATIC), name="static"),
        ],
    )

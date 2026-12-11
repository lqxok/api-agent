"""Local command line for loading OpenAPI sources and running an agent task."""

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from api_agent.adapters.deepseek import deepseek_model
from api_agent.adapters.native_mcp import prepare_native_mcp
from api_agent.agent.graph import Agent
from api_agent.agent.state import RunResult
from api_agent.config import Settings
from api_agent.evaluation.dataset import load_cases
from api_agent.evaluation.suite import (
    evaluate_case,
    publish,
    result_from_trace,
    summarize,
)
from api_agent.execution.errors import AgentError
from api_agent.execution.executor import Executor
from api_agent.execution.security import URLPolicy
from api_agent.importers.loader import load_spec
from api_agent.importers.source import prepare_document
from api_agent.observability.redaction import redact
from api_agent.observability.trace import TraceWriter, read_trace
from api_agent.registry.models import MCPConnection
from api_agent.registry.registry import Registry


async def load_catalog(config: Path, *, trace: TraceWriter | None = None) -> tuple[Registry, URLPolicy]:
    """Build a catalog from operator-selected sources and exact HTTPS hosts."""
    settings = await load_spec(config, URLPolicy(), root=config.parent.resolve())
    hosts = settings.get("allowed_hosts", [])
    sources = settings.get("sources", [])
    mcp_sources = settings.get("mcp_sources", [])
    if not isinstance(hosts, list) or not all(isinstance(host, str) for host in hosts):
        raise AgentError("invalid_config", "allowed_hosts must be a list of host names.")
    if not isinstance(sources, list) or not isinstance(mcp_sources, list) or not (sources or mcp_sources):
        raise AgentError("invalid_config", "Configure at least one source.")
    policy = URLPolicy(frozenset(host.strip().lower() for host in hosts))
    registry = Registry()
    for source in sources:
        if not isinstance(source, dict) or not all(isinstance(source.get(key), str) for key in ("id", "spec")):
            raise AgentError("invalid_config", "Each source needs an id and spec.")
        include = source.get("include")
        if include is not None and (
            not isinstance(include, list) or not all(isinstance(item, str) for item in include)
        ):
            raise AgentError("invalid_config", "include must be a list of operation IDs.")
        spec_path = source["spec"]
        limit = source.get("max_spec_bytes", 10 * 1024**2)
        if type(limit) is not int or not 1 <= limit <= 32 * 1024**2:
            raise AgentError("invalid_config", "max_spec_bytes must be between 1 byte and 32 MiB.")
        import_id = str(uuid4())
        started = perf_counter()
        try:
            spec = await load_spec(spec_path, policy, root=config.parent.resolve(), max_bytes=limit)
            fetched = perf_counter()
            imported = await prepare_document(
                spec, source["id"], policy, base_url=source.get("base_url"),
                include=set(include) if include is not None else None,
            )
            registry.register(imported)
        except AgentError as error:
            if trace:
                trace.write(import_id, "import_failed", source=source["id"], error=error.code)
            raise
        if trace:
            trace.write(
                import_id, "import_completed", source=imported.source_id,
                source_hash=imported.document_hash, tool_count=len(imported.tools),
                spec_fetch_ms=(fetched - started) * 1000, spec_convert_ms=(perf_counter() - fetched) * 1000,
            )
    for entry in mcp_sources:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise AgentError("invalid_config", "Every MCP source needs a source ID.")
        include = entry.get("include")
        if not isinstance(include, list) or not all(isinstance(item, str) for item in include):
            raise AgentError("invalid_config", "Every MCP source needs an explicit list of approved tools.")
        if entry.get("transport") == "stdio" and isinstance(entry.get("script"), str):
            try:
                script = (config.parent / entry["script"]).resolve(strict=True)
            except OSError:
                raise AgentError("invalid_config", "The selected MCP script is unavailable.") from None
            if not script.is_relative_to(config.parent) or script.suffix.lower() != ".py" or not script.is_file():
                raise AgentError("policy_denied", "MCP needs a trusted Python script in the config directory.")
            connection = MCPConnection(script=script)
        elif entry.get("transport") == "streamable_http" and isinstance(entry.get("url"), str):
            connection = MCPConnection(endpoint=entry["url"])
        else:
            raise AgentError("invalid_config", "MCP transport must be stdio or streamable_http.")
        imported = await prepare_native_mcp(connection, entry["id"], policy, include=set(include))
        registry.register(imported)
        if trace:
            trace.write(
                str(uuid4()), "import_completed", source=imported.source_id,
                source_type="mcp", source_hash=imported.document_hash, tool_count=len(imported.tools),
            )
    return registry, policy


async def _evaluate(args: argparse.Namespace) -> int:
    cases, digest = load_cases(Path(args.dataset))
    directory = Path(args.trace_dir)
    traces = TraceWriter(directory)
    rows = []
    if args.live:
        settings = Settings()
        if args.run_id or not settings.run_live_tests or not args.config:
            raise AgentError("invalid_eval", "Live evaluation requires config, RUN_LIVE_TESTS=1 and no replay IDs.")
        selected = args.case or list(cases)
        if len(selected) > 30 or len(set(selected)) != len(selected) or any(case_id not in cases for case_id in selected):
            raise AgentError("invalid_eval", "Choose up to 30 distinct case IDs for one Live evaluation.")
        model = deepseek_model(settings)
        traces = TraceWriter(directory, secrets=(settings.deepseek_api_key.get_secret_value(),))
        registry, policy = await load_catalog(Path(args.config).resolve(), trace=traces)
        catalog = {source.source_id: source for source in registry.sources()}
        slot = asyncio.Semaphore(3)

        async def run_case(case_id: str) -> dict:
            async with slot:
                return await run_one(case_id)

        async def run_one(case_id: str) -> dict:
            case = cases[case_id]
            filters = set(case.sources) if case.sources else None
            active = registry if not case.dynamic_source else Registry()
            agent = Agent(active, Executor(policy), model, max_steps=case.max_steps, trace=traces)
            registration = None
            snapshot = {}
            started = perf_counter()
            try:
                if case.dynamic_source:
                    wanted = filters or set(catalog)
                    if not wanted.issubset(catalog) or case.dynamic_source not in wanted:
                        raise AgentError("invalid_eval", "Dynamic benchmark source is missing from the catalog.")
                    for source_id in sorted(wanted - {case.dynamic_source}):
                        active.register(catalog[source_id])
                    before = sorted(active.snapshot())
                    active.register(catalog[case.dynamic_source])
                    after = sorted(active.snapshot())
                    registration = {"source": case.dynamic_source, "before": before, "after": after}
                snapshot = active.snapshot(filters)
                outcome = await agent.run(case.task, source_ids=filters)
            except AgentError as error:
                run_id = str(uuid4())
                latency = (perf_counter() - started) * 1000
                traces.write(run_id, "run_started", case_id=case_id, model=settings.deepseek_model)
                traces.write(run_id, "run_completed", termination=error.code, latency_ms=latency)
                outcome = RunResult(run_id, error.code, "", (), latency)
            schemas = {name: {"execution": tool.execution_schema, "model": tool.model_schema}
                       for name, (tool, _) in snapshot.items()}
            events = read_trace(traces.path_for(outcome.run_id))
            score = evaluate_case(case, outcome, events=events, schemas=schemas)
            if registration is not None:
                score["registration"] = registration
            return score

        rows = await asyncio.gather(*(run_case(case_id) for case_id in selected))
        tier = "live"
    else:
        tier = args.tier
        seen_runs: set[str] = set()
        for assignment in args.run_id:
            case_id, separator, run_id = assignment.partition("=")
            if not separator or case_id not in cases:
                raise AgentError("invalid_eval", "Use a known case ID followed by = and a trace run UUID.")
            try:
                events = read_trace(traces.path_for(run_id))
                outcome = result_from_trace(events)
            except (OSError, ValueError, KeyError, TypeError):
                raise AgentError("invalid_trace", "Unable to read a supplied run trace.") from None
            if outcome.run_id in seen_runs:
                raise AgentError("invalid_eval", "Each recorded run must be supplied only once per report.")
            seen_runs.add(outcome.run_id)
            rows.append(evaluate_case(cases[case_id], outcome, events=events))
    report = summarize(rows, tier=tier, dataset_hash=digest, cases=len(cases))
    files = publish(report, Path(args.output))
    print(json.dumps({"reports": [str(file) for file in files], "counts": report["counts"]}, ensure_ascii=False))
    return 0


async def _main(args: argparse.Namespace) -> int:
    if args.command == "eval":
        return await _evaluate(args)
    if not args.config:
        raise AgentError("invalid_config", "Provide --config for this command.")
    config = Path(args.config).resolve()
    if args.command == "catalog":
        registry, _ = await load_catalog(config)
        print(json.dumps([{
            "source": source.source_id,
            "source_type": "mcp" if source.mcp_connection else "openapi",
            "warnings": source.warnings,
            "tools": [{"name": tool.name, "model_compatible": tool.model_compatible,
                       "warnings": tool.warnings} for tool in source.tools],
        } for source in registry.sources()], ensure_ascii=False, indent=2))
        return 0
    if args.command == "serve":
        import uvicorn

        from api_agent.api.app import make_app

        trace_dir = Path(args.trace_dir)
        registry, policy = await load_catalog(config, trace=TraceWriter(trace_dir))
        application = make_app(registry, policy, trace_dir=trace_dir)
        server = uvicorn.Server(uvicorn.Config(application, host="127.0.0.1", port=args.port, access_log=False))
        await server.serve()
        return 0 if server.started else 1
    settings = Settings()
    model = deepseek_model(settings)
    secrets = (settings.deepseek_api_key.get_secret_value(),) if settings.deepseek_api_key else ()
    trace = TraceWriter(Path(args.trace_dir), secrets=secrets)
    registry, policy = await load_catalog(config, trace=trace)
    agent = Agent(registry, Executor(policy), model, trace=trace)
    result = await agent.run(args.task, source_ids=set(args.source) if args.source else None)
    print(json.dumps(redact(asdict(result), secrets=secrets), ensure_ascii=False, indent=2))
    return 0 if result.termination == "completed" else 1


def main() -> int:
    """Parse a catalog or run command and return its process exit status."""
    parser = argparse.ArgumentParser(prog="api-agent")
    parser.add_argument("--config")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("catalog")
    run = commands.add_parser("run")
    run.add_argument("task")
    run.add_argument("--source", action="append")
    run.add_argument("--trace-dir", default="data/traces")
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765, choices=range(1024, 65536), metavar="PORT")
    serve.add_argument("--trace-dir", default="data/traces")
    evaluate = commands.add_parser("eval")
    evaluate.add_argument("--dataset", required=True)
    evaluate.add_argument("--trace-dir", default="data/traces")
    evaluate.add_argument("--output", default="data/evaluations")
    evaluate.add_argument("--tier", choices=["deterministic", "mock", "live"], default="deterministic")
    evaluate.add_argument("--run-id", action="append", default=[], metavar="CASE=UUID")
    evaluate.add_argument("--live", action="store_true")
    evaluate.add_argument("--case", action="append", help="Select a case for Live evaluation.")
    try:
        return asyncio.run(_main(parser.parse_args()))
    except AgentError as error:
        parser.exit(2, f"{error.code}: {error}\n")
    except ValueError as error:
        # Configuration validation errors can contain input values.
        if str(error).startswith("Set DEEPSEEK_"):
            parser.exit(2, f"{error}\n")
        parser.exit(2, "Invalid project configuration.\n")
    except KeyboardInterrupt:
        parser.exit(130, "Run cancelled.\n")


if __name__ == "__main__":
    raise SystemExit(main())

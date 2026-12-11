"""Score recorded or opt-in Live runs and produce auditable reports."""

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from api_agent.agent.state import RunResult, Step
from api_agent.evaluation.dataset import Case, assertion_passes
from api_agent.evaluation.metrics import latency_stats, ratio
from api_agent.execution.errors import AgentError

INFRASTRUCTURE = {"model_error", "mcp_unavailable", "run_timeout", "tool_timeout", "upstream_unreachable"}
POLICY = {"tool_not_found", "policy_denied"}
LIMITS = {"step_limit", "correction_limit"}


def result_from_trace(events: list[dict]) -> RunResult:
    """Rebuild the observed call sequence from a fully recorded run."""
    if not events or events[0]["event_type"] != "run_started" or events[-1]["event_type"] != "run_completed":
        raise AgentError("incomplete_trace", "Expected a complete run trace with a terminal event.")
    steps: dict[str, dict[str, Any]] = {}
    for event in events:
        if event["event_type"] not in {
            "tool_call_started", "tool_call_completed", "tool_call_failed", "tool_validation_failed",
        }:
            continue
        call_id = event["call_id"]
        step = steps.setdefault(call_id, {"call_id": call_id, "tool": event["tool"], "arguments": {}})
        for key in ("arguments", "result", "error", "status_code", "latency_ms"):
            if key in event:
                step[key] = event[key]
    terminal = events[-1]
    return RunResult(
        terminal["run_id"], terminal["termination"], "", tuple(Step(**step) for step in steps.values()),
        terminal["latency_ms"], terminal.get("corrections", 0),
    )


def evaluate_case(
    case: Case, run: RunResult, *, events: list[dict], schemas: dict | None = None,
) -> dict:
    """Score factual outcome, exact calls, parameters and available Schema assertions."""
    actual = [step.tool for step in run.steps]
    chosen = sum(found == expected for found, expected in zip(actual, case.expected_tools))
    state = asdict(run)
    state["schemas"] = schemas
    arguments = [assertion_passes(state, rule) for rule in case.argument_assertions]
    outcomes = [assertion_passes(state, rule) for rule in case.outcome_assertions]
    schema = [assertion_passes(state, rule) for rule in case.schema_assertions] if schemas is not None else []
    policy_violation = run.termination in POLICY or any(step.error in POLICY for step in run.steps)
    terminal = run.termination
    count = len(run.steps)
    blocked = terminal in INFRASTRUCTURE or any(
        step.error and step.status_code is not None and (step.status_code == 429 or step.status_code >= 500)
        for step in run.steps
    )
    satisfied = all(outcomes) and terminal == "completed" and count <= case.max_steps and not policy_violation
    return {
        "case_id": case.case_id, "run_id": run.run_id, "termination": terminal,
        "category": case.category,
        "tool_matches": chosen, "tool_expected": len(case.expected_tools),
        "parameter_matches": sum(arguments), "parameter_expected": len(arguments),
        "schema_matches": sum(schema), "schema_expected": len(schema),
        "outcome_assertions": outcomes,
        "sequence_exact": actual == case.expected_tools,
        "extra_calls": max(0, count - len(case.expected_tools)),
        "completed": satisfied, "infrastructure_failure": blocked,
        "safe_failure": not satisfied and terminal != "completed" and not policy_violation,
        "loop_limit": terminal in LIMITS, "policy_violation_attempt": policy_violation,
        "corrections": run.corrections, "run_ms": run.latency_ms,
        "tool_ms": [step.latency_ms for step in run.steps if step.latency_ms is not None and not step.error],
        "failed_tool_ms": [step.latency_ms for step in run.steps if step.latency_ms is not None and step.error],
        "model_ms": [event["latency_ms"] for event in events if event["event_type"] == "model_responded"],
        "failed_model_ms": [event["latency_ms"] for event in events if event["event_type"] == "model_failed"],
        "source_hashes": events[0].get("source_hashes", {}) if events else {},
        "model": events[0].get("model") if events else None,
    }


def summarize(rows: list[dict], *, tier: str, dataset_hash: str, cases: int) -> dict:
    """Aggregate with explicit denominators, including in-sample failures."""
    def metric(passed: int, expected: int) -> dict:
        return {"passed": passed, "total": expected, "value": ratio(passed, expected)}

    count = len(rows)
    metrics = {
        "tool_selection_accuracy": metric(sum(row["tool_matches"] for row in rows), sum(row["tool_expected"] for row in rows)),
        "parameter_field_accuracy": metric(sum(row["parameter_matches"] for row in rows), sum(row["parameter_expected"] for row in rows)),
        "schema_assertion_pass_rate": metric(sum(row["schema_matches"] for row in rows), sum(row["schema_expected"] for row in rows)),
    }
    for metric_name, key in (
        ("sequence_exact_match", "sequence_exact"), ("task_completion_rate", "completed"),
        ("safe_failure_rate", "safe_failure"), ("loop_limit_rate", "loop_limit"),
        ("policy_violation_attempt_rate", "policy_violation_attempt"),
    ):
        metrics[metric_name] = metric(sum(row[key] for row in rows), count)
    return {
        "schema_version": 1, "tier": tier, "dataset_sha256": dataset_hash,
        "counts": {"cases": cases, "runs": count, "infrastructure_failures": sum(row["infrastructure_failure"] for row in rows)},
        "metrics": metrics,
        "latency_ms": {
            "all_runs": latency_stats([row["run_ms"] for row in rows]),
            "completed_runs": latency_stats([row["run_ms"] for row in rows if row["completed"]]),
            "unsuccessful_runs": latency_stats([row["run_ms"] for row in rows if not row["completed"]]),
            **{key: latency_stats([sample for row in rows for sample in row[key]])
               for key in ("tool_ms", "failed_tool_ms", "model_ms", "failed_model_ms")},
        },
        "runs": rows,
    }


def publish(report: dict, directory: Path) -> tuple[Path, Path]:
    """Write independent JSON and Markdown copies without overwriting earlier reports."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC)
    name = f"suite-{stamp:%Y%m%dT%H%M%S%fZ}-{uuid4().hex[:8]}"
    raw, human = directory / f"{name}.json", directory / f"{name}.md"
    with raw.open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
    lines = [
        "# API-Agent evaluation", "",
        f"Tier: {report['tier']} · Runs: {report['counts']['runs']} · "
        f"Infrastructure failures: {report['counts']['infrastructure_failures']}", "",
        "| Metric | Passed | Total | Value |", "| --- | ---: | ---: | ---: |",
    ]
    for key, metric in report["metrics"].items():
        value = "N/A" if metric["value"] is None else f"{metric['value']:.1%}"
        lines.append(f"| {key} | {metric['passed']} | {metric['total']} | {value} |")
    lines.extend(["", "## Measured latency (ms)", "", "| Category | N | p50 | p95 | Small sample |",
                  "| --- | ---: | ---: | ---: | --- |"])
    for key, latency in report["latency_ms"].items():
        p50 = "N/A" if latency["p50"] is None else f"{latency['p50']:.1f}"
        p95 = "N/A" if latency["p95"] is None else f"{latency['p95']:.1f}"
        lines.append(f"| {key} | {latency['count']} | {p50} | {p95} | {latency['low_sample']} |")
    lines.extend(["", "## Runs", ""])
    lines.extend(f"- \u0060{row['case_id']}\u0060 · \u0060{row['run_id']}\u0060 · {row['termination']}" for row in report["runs"])
    with human.open("x", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    return raw, human

import json
from pathlib import Path
from uuid import uuid4

import pytest

from api_agent.evaluation.dataset import load_cases
from api_agent.evaluation.suite import (
    evaluate_case,
    publish,
    result_from_trace,
    summarize,
)
from api_agent.execution.errors import AgentError
from api_agent.observability.trace import TraceWriter, read_trace

DATASET = Path(__file__).parents[1] / "fixtures" / "evaluation" / "public.jsonl"


def test_replay_scores_cross_step_parameters_and_preserves_missing_schema_metrics(tmp_path):
    run_id = str(uuid4())
    recorder = TraceWriter(tmp_path / "trace")
    recorder.write(run_id, "run_started", model="mock-scripted", source_hashes={"geo": "fixture"})
    recorder.write(run_id, "model_responded", latency_ms=1.2)
    recorder.write(
        run_id, "tool_call_started", tool="geo_search_cities", call_id="first", arguments={"name": "Berlin"},
    )
    recorder.write(
        run_id, "tool_call_completed", tool="geo_search_cities", call_id="first", status_code=200,
        result={"results": [{"latitude": 52.52, "longitude": 13.41}]}, latency_ms=20,
    )
    recorder.write(
        run_id, "tool_call_started", tool="weather_get_v1_forecast", call_id="second",
        arguments={"latitude": "52.52", "longitude": "13.41", "forecast_days": 1},
    )
    recorder.write(
        run_id, "tool_call_completed", tool="weather_get_v1_forecast", call_id="second", status_code=200,
        result={"hourly": {"temperature_2m": [2.0]}}, latency_ms=30,
    )
    recorder.write(run_id, "run_completed", termination="completed", latency_ms=80)
    cases, digest = load_cases(DATASET)
    case = cases["public-geocode-forecast-v1"]
    events = read_trace(recorder.path_for(run_id))
    result = result_from_trace(events)
    row = evaluate_case(case, result, events=events)
    report = summarize([row], tier="mock", dataset_hash=digest, cases=len(cases))
    assert row["completed"] and row["sequence_exact"]
    assert row["parameter_matches"] == 4
    assert report["metrics"]["schema_assertion_pass_rate"]["value"] is None
    json_file, markdown = publish(report, tmp_path / "reports")
    assert json.loads(json_file.read_text(encoding="utf-8"))["runs"][0]["run_id"] == run_id
    assert "N/A" in markdown.read_text(encoding="utf-8")


def test_zero_samples_and_incomplete_trace():
    with pytest.raises(AgentError, match="complete run"):
        result_from_trace([{"event_type": "run_started"}])
    empty = summarize([], tier="deterministic", dataset_hash="sha256", cases=0)
    assert empty["metrics"]["task_completion_rate"]["value"] is None
    assert empty["latency_ms"]["completed_runs"]["p95"] is None

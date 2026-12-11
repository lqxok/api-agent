from api_agent.agent.state import RunResult, Step
from api_agent.evaluation.metrics import ExpectedField, latency_stats, score_run


def test_evaluator_proves_cross_step_value_and_scores_failures():
    calls = (
        Step("lookup", "a", {}, {"items": [{"latitude": 52.50}]}),
        Step("forecast", "b", {"latitude": "52.5"}, {"current": {"temperature": 3}}),
    )
    fields = (
        ExpectedField(1, "latitude", result_step=0, result_path=("items", 0, "latitude"), numeric=True),
        ExpectedField(1, "longitude", equals="13.4"),
    )
    result = RunResult("r1", "completed", "ok", calls, 450)
    score = score_run(result, ("lookup", "forecast"), fields, outcome_passed=True)
    assert score["tool_selection"]["value"] == 1
    assert score["parameter_fields"]["value"] == 0.5
    assert score["task_completed"] and score["sequence_exact"]
    failure = score_run(
        RunResult("r2", "tool_timeout", "", calls[:1], 200),
        ("lookup", "forecast"), fields, outcome_passed=False,
    )
    assert failure["tool_selection"]["value"] == 0.5
    assert failure["parameter_fields"]["value"] == 0
    assert not failure["task_completed"] and not failure["sequence_exact"]
    assert latency_stats([])["p95"] is None
    assert latency_stats([10, 20, 30])["p50"] == 20

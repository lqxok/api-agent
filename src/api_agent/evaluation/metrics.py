"""Deterministic, small-sample scoring over actual agent runs."""

from dataclasses import dataclass
from math import ceil, isclose
from statistics import mean, median
from typing import Any

from api_agent.agent.state import RunResult


@dataclass(frozen=True)
class ExpectedField:
    """Match a gold value, or compare a request value with a prior response field."""

    step: int
    argument: str
    equals: Any = None
    result_step: int | None = None
    result_path: tuple[str | int, ...] = ()
    numeric: bool = False


def _field_matches(run: RunResult, field: ExpectedField) -> bool:
    try:
        actual = run.steps[field.step].arguments[field.argument]
        expected = field.equals
        if field.result_step is not None:
            expected = run.steps[field.result_step].result
            for part in field.result_path:
                expected = expected[part]
        if field.numeric:
            if isinstance(actual, bool) or isinstance(expected, bool):
                return False
            return isclose(float(actual), float(expected), rel_tol=0, abs_tol=0.0001)
        return type(actual) is type(expected) and actual == expected
    except (IndexError, KeyError, TypeError, ValueError):
        return False


def ratio(passed: int, total: int) -> float | None:
    """Use null when the denominator has no observations."""
    if not 0 <= passed <= total:
        raise ValueError("Invalid evaluation counts.")
    return passed / total if total else None


def score_run(
    result: RunResult, expected_tools: tuple[str, ...], expected_fields: tuple[ExpectedField, ...],
    *, outcome_passed: bool, max_steps: int = 8,
) -> dict:
    """Score a real trace against expected choices and independently asserted outcomes."""
    observed = tuple(step.tool for step in result.steps)
    correct_tools = sum(actual == expected for actual, expected in zip(observed, expected_tools))
    correct_parameters = sum(_field_matches(result, field) for field in expected_fields)
    complete = outcome_passed and result.termination == "completed" and len(observed) <= max_steps
    return {
        "run_id": result.run_id,
        "termination": result.termination,
        "tool_selection": {"passed": correct_tools, "total": len(expected_tools),
                           "value": ratio(correct_tools, len(expected_tools))},
        "parameter_fields": {"passed": correct_parameters, "total": len(expected_fields),
                             "value": ratio(correct_parameters, len(expected_fields))},
        "sequence_exact": observed == expected_tools,
        "extra_tool_calls": max(len(observed) - len(expected_tools), 0),
        "task_completed": complete,
        "run_e2e_ms": result.latency_ms,
        "tool_ms": [step.latency_ms for step in result.steps if step.latency_ms is not None],
        "corrections": result.corrections,
    }


def latency_stats(samples: list[float]) -> dict:
    """Report measured milliseconds and identify small samples."""
    values = sorted(samples)
    return {
        "count": len(values),
        "mean": mean(values) if values else None,
        "p50": median(values) if values else None,
        "p95": values[ceil(0.95 * len(values)) - 1] if values else None,
        "max": values[-1] if values else None,
        "low_sample": len(values) < 20,
    }

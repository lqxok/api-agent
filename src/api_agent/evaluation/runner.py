"""Store a small Live pilot report alongside its local, ignored traces."""

import json
from datetime import UTC, datetime
from pathlib import Path
from platform import python_version

from api_agent.evaluation.metrics import latency_stats, ratio


def save_pilot(
    root: Path, case_id: str, scores: list[dict], *,
    model: str, source_hashes: dict[str, str], spec_assertions: list[bool],
) -> Path:
    """Write measured pilot data, preserving previous runs as independent reports."""
    root.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    path = root / f"{case_id}-{now:%Y%m%dT%H%M%S%fZ}.json"
    count = len(scores)
    schema_passed = sum(spec_assertions)
    results = {
        "report_schema_version": 1,
        "tier": "live",
        "pilot": True,
        "dataset_id": case_id,
        "timestamp": now.isoformat(),
        "environment": {"model": model, "python": python_version(), "thinking": False},
        "source_hashes": source_hashes,
        "counts": {"runs": count},
        "metrics": {
            "task_completion_rate": ratio(sum(score["task_completed"] for score in scores), count),
            "sequence_exact_match_rate": ratio(sum(score["sequence_exact"] for score in scores), count),
            "schema_assertions": {"passed": schema_passed, "total": len(spec_assertions),
                                  "value": ratio(schema_passed, len(spec_assertions))},
            "run_e2e_ms_success": latency_stats([s["run_e2e_ms"] for s in scores if s["task_completed"]]),
            "run_e2e_ms_failure": latency_stats([s["run_e2e_ms"] for s in scores if not s["task_completed"]]),
        },
        "runs": scores,
    }
    with path.open("x", encoding="utf-8") as file:
        json.dump(results, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
    return path

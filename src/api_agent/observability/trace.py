"""Append-only, versioned JSONL records with tolerant reading of a torn final line."""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from api_agent.observability.redaction import redact

logger = logging.getLogger(__name__)


class TraceWriter:
    """Write redacted events to one file per run without affecting tool execution."""

    def __init__(self, root: Path, *, secrets: tuple[str, ...] = ()) -> None:
        self.root = root
        self._secrets = secrets

    def path_for(self, run_id: str) -> Path:
        """Construct a trace path from a canonical UUID."""
        return self.root / f"{UUID(run_id)}.jsonl"

    def write(self, run_id: str, event_type: str, **fields: Any) -> None:
        """Append one event and log an I/O failure without retrying the operation."""
        try:
            path = self.path_for(run_id)
            event = {
                **redact(fields, secrets=self._secrets),
                "schema_version": 1,
                "event_id": str(uuid4()),
                "run_id": run_id,
                "timestamp": datetime.now(UTC).isoformat(),
                "event_type": event_type,
            }
            line = json.dumps(event, ensure_ascii=False, allow_nan=False)
            self.root.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as stream:
                stream.write(line + "\n")
        except (OSError, ValueError, TypeError):
            logger.warning("Could not record an API-Agent trace event for %s.", event_type)


def read_trace(path: Path) -> list[dict[str, Any]]:
    """Read all complete events, ignoring only an unterminated final line."""
    events = []
    with path.open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                break
            events.append(json.loads(line))
    return events

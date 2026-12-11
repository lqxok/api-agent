from uuid import uuid4

from api_agent.observability.trace import TraceWriter, read_trace


def test_trace_records_redacts_and_ignores_a_torn_last_line(tmp_path):
    run = str(uuid4())
    trace = TraceWriter(tmp_path, secrets=("config-value",))
    trace.write(run, "run_started", source="x")
    trace.write(run, "tool_call_completed", arguments={"api_key": "arg-value", "id": "record-1"},
                result={"text": "config-value"})
    path = trace.path_for(run)
    with path.open("ab") as handle:
        handle.write(b'{"event_type":')
    events = read_trace(path)
    assert [event["event_type"] for event in events] == ["run_started", "tool_call_completed"]
    assert events[1]["arguments"]["id"] == "record-1"
    assert all(event["schema_version"] == 1 and event["run_id"] == run for event in events)
    assert "arg-value" not in path.read_text(encoding="utf-8")
    assert "config-value" not in path.read_text(encoding="utf-8")

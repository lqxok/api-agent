import pytest
from langchain_core.messages import AIMessage, ToolMessage

from api_agent.agent.graph import Agent
from api_agent.execution.errors import AgentError
from api_agent.execution.executor import ToolResult
from api_agent.observability.trace import TraceWriter, read_trace
from api_agent.registry.models import OpenAPIBinding, Source, ToolSpec
from api_agent.registry.registry import Registry


@pytest.fixture
def one_tool():
    def register(method="GET"):
        registry = Registry()
        schema = {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}
        tool = ToolSpec(
            tool_id="test:get", name="test_get", source_id="test", description="Look up a record.",
            execution_schema=schema, model_schema=schema, schema_hash="x",
            binding=OpenAPIBinding(
                component_name="get", method=method, path="/get", origin="https://example.test"
            ),
        )
        registry.register(Source("test", "x", "x", {}, tool.binding.origin, (tool,)))
        return registry

    return register


class Model:
    def __init__(self, correct):
        self.correct = correct
        self.rounds = 0

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        self.rounds += 1
        last = messages[-1]
        if isinstance(last, ToolMessage) and last.status == "success":
            return AIMessage(content="Found it.")
        if self.rounds > 1:
            assert isinstance(last, ToolMessage) and last.status == "error"
            assert last.tool_call_id == "1"
        return AIMessage(content="", tool_calls=[{
            "name": "test_get", "args": {"id": 7} if self.rounds > 1 and self.correct else {},
            "id": str(self.rounds),
        }])


class Executor:
    def __init__(self):
        self.sent = []

    async def invoke(self, tool, source, arguments, **kwargs):
        if "id" not in arguments:
            raise AgentError("validation_failed", "id is required.", correctable=True)
        self.sent.append(arguments)
        return ToolResult({"id": 7}, 200, 1.0)


@pytest.mark.asyncio
@pytest.mark.parametrize(("correct", "termination"), [(True, "completed"), (False, "correction_limit")])
async def test_correction_success_and_limit(one_tool, tmp_path, correct, termination):
    trace = TraceWriter(tmp_path)
    executor = Executor()
    result = await Agent(one_tool(), executor, Model(correct), trace=trace).run("Find a record.")
    assert result.termination == termination
    assert result.corrections == 1
    assert executor.sent == ([{"id": 7}] if correct else [])
    events = read_trace(trace.path_for(result.run_id))
    assert events[0]["event_type"] == "run_started"
    assert events[-1]["termination"] == termination
    assert sum(event["event_type"] == "correction_requested" for event in events) == 1

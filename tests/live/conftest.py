from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio

from api_agent.cli import load_catalog
from api_agent.config import Settings
from api_agent.execution.errors import AgentError
from api_agent.execution.executor import Executor
from api_agent.observability.trace import TraceWriter


@pytest_asyncio.fixture(scope="session")
async def public_catalog():
    """Download and curate pinned public contracts once per test session."""
    settings = Settings()
    if not settings.run_live_tests:
        pytest.skip("Set RUN_LIVE_TESTS=1 to run public API checks")
    trace = TraceWriter(Path("data/traces/live"))
    catalog, policy = await load_catalog(Path("configs/sources.example.yaml").resolve(), trace=trace)
    return catalog, Executor(policy), trace


@pytest.fixture
def record_public_request():
    async def run(executor, trace, tool, source, arguments):
        run_id = str(uuid4())
        request = tool.binding.model_dump(exclude={"component_name", "operation_id"})
        trace.write(run_id, "tool_call_started", request=request, tool=tool.name, arguments=arguments)
        try:
            result = await executor.invoke(tool, source, arguments)
        except AgentError as error:
            trace.write(run_id, "tool_call_failed", tool=tool.name, request=request, error=error.code)
            raise
        trace.write(
            run_id, "tool_call_completed", request=request, tool=tool.name,
            status_code=result.status_code, latency_ms=result.latency_ms, result=result.content,
        )
        return result

    return run

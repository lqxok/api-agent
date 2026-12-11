"""State and result records for a bounded agent run."""

from dataclasses import dataclass
from typing import Any, TypedDict

from langchain_core.messages import BaseMessage
from langchain_core.messages.tool import ToolCall


@dataclass(frozen=True)
class Step:
    """One model-selected tool attempt."""

    tool: str
    call_id: str
    arguments: dict[str, Any]
    result: Any = None
    status_code: int | None = None
    latency_ms: float | None = None
    error: str | None = None


@dataclass(frozen=True)
class RunResult:
    """Answer or controlled failure with actual tool attempts."""

    run_id: str
    termination: str
    answer: str
    steps: tuple[Step, ...]
    latency_ms: float
    corrections: int = 0


class AgentState(TypedDict):
    """Mutable workflow state stored by LangGraph between nodes."""

    messages: list[BaseMessage]
    pending: list[ToolCall]
    termination: str
    answer: str

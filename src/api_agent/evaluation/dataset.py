"""Read a versioned evaluation dataset with explicit gold criteria."""

import hashlib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from api_agent.execution.errors import AgentError


class Assertion(BaseModel):
    """A comparison over the run, or a field reference back to a prior response."""

    model_config = ConfigDict(extra="forbid")
    path: list[str | int]
    op: Literal["equals", "numeric", "contains", "one_of", "type", "nonempty", "exists"] = "equals"
    value: Any = None
    from_path: list[str | int] | None = None


class Case(BaseModel):
    """One gold task, its expected sequence and objective checks."""

    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    category: Literal["general", "single", "dependent", "cross_service", "dynamic", "correction"] = "general"
    dynamic_source: str | None = None
    task: str = Field(min_length=1, max_length=10_000)
    sources: list[str] = Field(default_factory=list)
    expected_tools: list[str] = Field(default_factory=list)
    argument_assertions: list[Assertion] = Field(default_factory=list)
    outcome_assertions: list[Assertion] = Field(min_length=1)
    schema_assertions: list[Assertion] = Field(default_factory=list)
    max_steps: int = Field(default=8, ge=1, le=16)


def load_cases(path: Path) -> tuple[dict[str, Case], str]:
    """Read small JSON Lines inputs with unique IDs and a content digest."""
    try:
        with path.open("rb") as file:
            raw = file.read(1024**2 + 1)
        if len(raw) > 1024**2:
            raise AgentError("invalid_dataset", "Dataset exceeds 1 MiB.")
        cases: dict[str, Case] = {}
        for line in raw.splitlines():
            if line.strip():
                case = Case.model_validate_json(line)
                if case.case_id in cases:
                    raise AgentError("invalid_dataset", "Dataset case IDs must be unique.")
                cases[case.case_id] = case
        return cases, hashlib.sha256(raw).hexdigest()
    except (OSError, ValidationError):
        raise AgentError("invalid_dataset", "Cannot load the dataset. Check its path and JSON Lines schema.") from None


def assertion_passes(document: dict, rule: Assertion) -> bool:
    """Evaluate an assertion without interpreting code from the dataset."""
    def value_at(parts: list[str | int]) -> Any:
        result = document
        for part in parts:
            if isinstance(part, int) and part < 0:
                raise IndexError()
            result = result[part]
        return result

    try:
        actual = value_at(rule.path)
        expected = value_at(rule.from_path) if rule.from_path is not None else rule.value
        if rule.op == "exists":
            return True
        if rule.op == "nonempty":
            return isinstance(actual, (list, dict, str)) and bool(actual)
        if rule.op == "contains":
            return isinstance(actual, (list, dict, str)) and expected in actual
        if rule.op == "one_of":
            return isinstance(expected, list) and any(type(actual) is type(item) and actual == item for item in expected)
        if rule.op == "type":
            types = {
                "object": (dict,), "array": (list,), "string": (str,), "boolean": (bool,),
                "integer": (int,), "number": (int, float), "null": (type(None),),
            }
            return type(actual) in types.get(expected, ())
        if rule.op == "numeric":
            return type(actual) is not bool and type(expected) is not bool and abs(float(actual) - float(expected)) <= 0.0001
        return type(actual) is type(expected) and actual == expected
    except (IndexError, KeyError, TypeError, ValueError, OverflowError):
        return False

"""Atomic in-memory registration and independent per-run views."""

from copy import deepcopy

from api_agent.execution.errors import AgentError
from api_agent.registry.models import Source, ToolSpec


class Registry:
    """Store validated sources, enforcing catalog and exposure limits."""

    def __init__(self, *, max_tools: int = 128, max_exposed: int = 32) -> None:
        self._sources: dict[str, Source] = {}
        self.max_tools = max_tools
        self.max_exposed = max_exposed

    def register(self, source: Source) -> bool:
        """Atomically add or replace a source, returning whether the catalog changed."""
        previous = self._sources.get(source.source_id)
        if previous and previous.revision == source.revision:
            return False
        pending = {**self._sources, source.source_id: source}
        tools = [tool for item in pending.values() for tool in item.tools]
        if len(tools) > self.max_tools:
            raise AgentError("tool_limit", "Catalog has too many operations. Apply an include filter.")
        if len({tool.name for tool in tools}) != len(tools):
            raise AgentError("tool_collision", "Tool names collide across registered sources.")
        self._sources = {**self._sources, source.source_id: deepcopy(source)}
        return True

    def remove(self, source_id: str) -> bool:
        """Remove a source without changing already obtained snapshots."""
        return self._sources.pop(source_id, None) is not None

    def snapshot(
        self, source_ids: set[str] | None = None,
    ) -> dict[str, tuple[ToolSpec, Source]]:
        """Return the tools safe for one run, keyed by the public model tool name."""
        if source_ids is not None and not source_ids.issubset(self._sources):
            raise AgentError("unknown_source", "A selected source is not registered.")
        selected = {
            tool.name: (tool, source)
            for source in self._sources.values()
            if source_ids is None or source.source_id in source_ids
            for tool in source.tools
            if tool.model_compatible
        }
        if len(selected) > self.max_exposed:
            raise AgentError("tool_limit", "Too many model tools. Select a smaller source set.")
        return deepcopy(selected)

    def sources(self) -> tuple[Source, ...]:
        """Return all imported sources without sharing mutable catalog state."""
        return deepcopy(tuple(self._sources.values()))

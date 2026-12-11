import pytest

from api_agent.execution.errors import AgentError
from api_agent.execution.security import URLPolicy
from api_agent.importers.loader import load_spec


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ['{"openapi":"3.0.3"}', "openapi: 3.0.3"])
async def test_loads_local_json_and_yaml(tmp_path, text):
    file = tmp_path / "spec"
    file.write_text(text, encoding="utf-8")
    assert (await load_spec(file, URLPolicy(), root=tmp_path))["openapi"] == "3.0.3"


@pytest.mark.asyncio
async def test_rejects_oversized_specs_aliases_and_paths_outside_root(tmp_path):
    folder = tmp_path / "allowed"
    folder.mkdir()
    file = folder / "spec"
    file.write_text("openapi: 3.1.0", encoding="utf-8")
    with pytest.raises(AgentError, match="byte limit"):
        await load_spec(file, URLPolicy(), root=folder, max_bytes=4)
    file.write_text("value: &a [1]\ncopy: *a\n", encoding="utf-8")
    with pytest.raises(AgentError, match="aliases"):
        await load_spec(file, URLPolicy(), root=folder)
    outside = tmp_path / "outside"
    outside.write_text("{}", encoding="utf-8")
    with pytest.raises(AgentError, match="configured directory"):
        await load_spec(outside, URLPolicy(), root=folder)

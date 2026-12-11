from importlib.metadata import version
from sys import version_info

import pytest
from langgraph.graph import StateGraph
from pydantic import SecretStr, ValidationError

from api_agent.adapters.deepseek import deepseek_model
from api_agent.adapters.fastmcp import openapi_server
from api_agent.adapters.mcp import mcp_tools
from api_agent.config import Settings


def test_locked_stack_imports():
    assert version_info[:2] == (3, 11)
    assert version("fastmcp") == "4.2.8"
    assert version("langchain") == "1.6.0"
    assert version("langgraph") == "1.3.2"
    assert version("langchain-openai") == "1.8.8"
    assert all(callable(item) for item in (StateGraph, openapi_server, mcp_tools))


def test_deepseek_configuration_from_environment(monkeypatch):
    key = "fixture-secret-only"
    monkeypatch.setenv("DEEPSEEK_API_KEY", key)
    monkeypatch.setenv("DEEPSEEK_MODEL", "smoke-test-model")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://api.example.test")
    settings = Settings(_env_file=None)
    assert isinstance(settings.deepseek_api_key, SecretStr)
    assert key not in repr(settings)
    model = deepseek_model(settings)
    assert model.model_name == "smoke-test-model"
    assert model.openai_api_base == "https://api.example.test/"
    assert model.extra_body == {"thinking": {"type": "disabled"}, "max_tokens": 512}
    assert model.use_responses_api is False
    assert key not in repr(model)


def test_missing_key_is_reported_without_creating_client(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        deepseek_model(Settings(_env_file=None))


def test_invalid_endpoint_does_not_echo_credentials():
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, deepseek_base_url="https://example.test/?token=fixture-secret")
    assert "fixture-secret" not in str(error.value)

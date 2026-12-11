import asyncio
import socket

import pytest

from api_agent.execution.errors import AgentError
from api_agent.execution.security import URLPolicy


@pytest.mark.asyncio
@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8000", "https://another.example", "http://public.example",
    "https://u:p@public.example", "https://public.example:8443",
])
async def test_rejects_outside_policy_without_dns(url):
    with pytest.raises(AgentError):
        await URLPolicy(frozenset({"public.example"})).check(url)


@pytest.mark.asyncio
async def test_allowlist_does_not_allow_private_dns_answers(monkeypatch):
    async def resolve(*args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.90", 443))]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
    with pytest.raises(AgentError, match="public addresses"):
        await URLPolicy(frozenset({"public.example"})).check("https://public.example")


@pytest.mark.asyncio
async def test_loopback_requires_exact_test_origin():
    assert await URLPolicy(test_origins=frozenset({"http://127.0.0.1:8001"})).check(
        "http://127.0.0.1:8001/spec"
    ) == "http://127.0.0.1:8001"

"""Outbound access policy for spec downloads and registered REST APIs."""

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx2

from api_agent.execution.errors import AgentError


@dataclass(frozen=True)
class URLPolicy:
    """Allow configured HTTPS hosts and explicitly approved test origins."""

    allowed_hosts: frozenset[str] = frozenset()
    test_origins: frozenset[str] = frozenset()

    async def check(self, url: str) -> str:
        """Validate the URL and resolve configured public hosts before use."""
        try:
            target = urlsplit(url)
            port = target.port
            host = target.hostname
        except ValueError:
            raise AgentError("policy_denied", "Invalid outbound URL.") from None
        if (
            not host or target.username is not None or target.password is not None
            or target.fragment or any(ord(c) <= 32 for c in url) or "\\" in url
        ):
            raise AgentError("policy_denied", "Invalid outbound URL.")
        origin = f"{target.scheme}://{target.netloc}"
        if target.scheme == "http" and host == "127.0.0.1" and origin in self.test_origins:
            return origin
        if target.scheme != "https" or host not in self.allowed_hosts or port not in (None, 443):
            raise AgentError("policy_denied", "Outbound origin is outside the HTTPS allowlist.")
        try:
            addresses = await asyncio.wait_for(
                asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM),
                timeout=5,
            )
        except (OSError, TimeoutError):
            raise AgentError("dns_failed", "Unable to resolve the allowed host.") from None
        ips = [ipaddress.ip_address(info[4][0]) for info in addresses]
        if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in ips):
            raise AgentError("policy_denied", "Outbound origin must resolve to public addresses.")
        return origin

    def http_client(
        self, *, base_url: str = "", transport: httpx2.AsyncBaseTransport | None = None,
    ) -> httpx2.AsyncClient:
        """Create a client that checks every outbound URL and disables redirects and proxies."""
        async def check_request(request: httpx2.Request) -> None:
            await self.check(str(request.url))

        return httpx2.AsyncClient(
            base_url=base_url, transport=transport, follow_redirects=False, trust_env=False,
            timeout=httpx2.Timeout(15, connect=5), event_hooks={"request": [check_request]},
        )

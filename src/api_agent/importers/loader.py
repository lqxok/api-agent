"""Bounded loading of local or allowlisted OpenAPI documents."""

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx2
import yaml

from api_agent.execution.errors import AgentError
from api_agent.execution.security import URLPolicy


async def load_spec(
    source: str | Path, policy: URLPolicy, *, root: Path, max_bytes: int = 10 * 1024**2,
) -> dict[str, Any]:
    """Read JSON or safe YAML from the configured directory or an HTTPS URL."""
    if isinstance(source, str) and "://" in source:
        try:
            async with asyncio.timeout(20), policy.http_client() as client:
                async with client.stream("GET", source) as response:
                    if response.status_code != 200:
                        raise AgentError("spec_fetch_failed", "Spec download did not return HTTP 200.")
                    content_type = response.headers.get("content-type", "").split(";")[0].lower()
                    if not (
                        content_type in (
                            "", "text/plain", "application/octet-stream", "text/yaml",
                            "text/x-yaml", "application/x-yaml",
                        ) or content_type.endswith(("/json", "+json", "/yaml", "+yaml"))
                    ):
                        raise AgentError("invalid_spec", "Unsupported spec content type.")
                    payload = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(payload) + len(chunk) > max_bytes:
                            raise AgentError("spec_too_large", "Spec exceeds the byte limit.")
                        payload.extend(chunk)
        except (TimeoutError, httpx2.HTTPError):
            raise AgentError("spec_fetch_failed", "Unable to download the specification.") from None
    else:
        def read_file() -> bytes:
            try:
                target = (root / source).resolve(strict=True)
                if not target.is_relative_to(root.resolve()) or not target.is_file():
                    raise AgentError("policy_denied", "Spec file must be in the configured directory.")
                with target.open("rb") as stream:
                    return stream.read(max_bytes + 1)
            except OSError:
                raise AgentError("spec_read_failed", "Unable to read the specification.") from None

        payload = await asyncio.to_thread(read_file)
    if len(payload) > max_bytes:
        raise AgentError("spec_too_large", "Spec exceeds the byte limit.")
    return parse_spec(payload)


def parse_spec(payload: bytes | bytearray) -> dict[str, Any]:
    """Decode a bounded byte payload using the same rules for files and uploads."""
    try:
        decoded = payload.decode("utf-8-sig")
        is_json = decoded.lstrip().startswith("{")
        if is_json:
            spec = json.loads(decoded)
        else:
            # JSON Schema semantics require a tree. Disallow YAML alias expansion.
            if any(isinstance(token, yaml.AliasToken) for token in yaml.scan(decoded)):
                raise AgentError("invalid_spec", "YAML aliases are outside the supported format.")
            spec = yaml.safe_load(decoded)
        if not isinstance(spec, dict):
            raise AgentError("invalid_spec", "The specification root must be an object.")
        # Reject non-JSON YAML scalars, NaN and unreasonably deep documents before use.
        checked = json.dumps(spec, allow_nan=False)
        return spec if is_json else json.loads(checked)
    except (UnicodeError, ValueError, yaml.YAMLError, TypeError, RecursionError):
        raise AgentError("invalid_spec", "Specification must be valid UTF-8 JSON or YAML.") from None

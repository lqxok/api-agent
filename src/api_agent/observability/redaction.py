"""Redact credentials and bound untrusted values before recording them."""

import re
from typing import Any

SENSITIVE = ("apikey", "authorization", "cookie", "token", "secret", "password", "credential")
SECRET_TEXT = re.compile(r"(?i)\b(?:bearer\s+[A-Za-z0-9._~+/-]+=*|sk-[A-Za-z0-9_-]{8,})")
KEY_VALUE = re.compile(
    r"""(?i)\b(api[_-]?key|password|cookie|(?:access[_-]?)?token|secret)(["']?\s*[:=]\s*)["']?[^&\s"',;}]+"""
)


def redact(value: Any, *, secrets: tuple[str, ...] = (), depth: int = 0) -> Any:
    """Make a bounded JSON-safe copy with known secrets and credential fields removed."""
    if depth >= 10:
        return "[truncated]"
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:80]:
            name = str(key)
            normalized = re.sub("[^a-z0-9]", "", name.lower())
            safe_key = redact(name, secrets=secrets, depth=depth + 1)
            result[safe_key] = (
                "[redacted]" if any(word in normalized for word in SENSITIVE)
                else redact(item, secrets=secrets, depth=depth + 1)
            )
        return result
    if isinstance(value, (tuple, list)):
        return [redact(item, secrets=secrets, depth=depth + 1) for item in value[:80]]
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[redacted]")
        value = SECRET_TEXT.sub("[redacted]", value)
        value = KEY_VALUE.sub(r"\1\2[redacted]", value)
        return value[:4096] + ("[truncated]" if len(value) > 4096 else "")
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return "[unsupported value]"

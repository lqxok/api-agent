"""Stable errors suitable for presenting to CLI callers and model tools."""


class AgentError(Exception):
    """An operation failed with a stable code and safe description."""

    def __init__(
        self, code: str, message: str, *, correctable: bool = False, status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.correctable = correctable
        self.status_code = status_code

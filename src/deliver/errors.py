"""Phase 5 delivery errors (EC-CFG-04, EC-MCP-*)."""

from __future__ import annotations


class DeliverError(Exception):
    """Raised when delivery preflight or MCP calls fail closed."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        self.code = code
        super().__init__(message)


__all__ = ["DeliverError"]

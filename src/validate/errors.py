"""Structured validate-stage failures (load / IO — not gate violations)."""

from __future__ import annotations


class ValidateError(Exception):
    """Abort validation plumbing with a stable edge-case code."""

    def __init__(self, message: str, *, code: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")

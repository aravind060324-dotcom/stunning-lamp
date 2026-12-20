"""Structured synthesize failures (EC-SYN-*)."""

from __future__ import annotations


class SynthesizeError(Exception):
    """Abort synthesis with a stable edge-case code."""

    def __init__(self, message: str, *, code: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")

"""Structured ingest failures (EC-ING-*)."""

from __future__ import annotations


class IngestError(Exception):
    """Abort ingest with a stable edge-case code."""

    def __init__(self, message: str, *, code: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")

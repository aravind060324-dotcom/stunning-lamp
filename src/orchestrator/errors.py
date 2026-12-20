"""Structured orchestrator failures (EC-ORCH-*)."""

from __future__ import annotations


class OrchestratorError(Exception):
    """Abort the weekly run with a stable edge-case code."""

    def __init__(self, message: str, *, code: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")

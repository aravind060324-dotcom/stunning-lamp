"""Structured theme failures (EC-THM-*)."""

from __future__ import annotations


class ThemeError(Exception):
    """Abort theming with a stable edge-case code."""

    def __init__(self, message: str, *, code: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")

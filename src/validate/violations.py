"""Structured validation violations (EC-VAL-* / EC-SYN-01)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

GateId = Literal["themes", "counts", "words", "pii", "verbatim"]


class Violation(BaseModel):
    """One gate failure — never publish when any exist."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    gate: GateId
    message: str = Field(min_length=1)

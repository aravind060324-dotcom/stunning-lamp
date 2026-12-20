"""Pydantic contracts for Review, ThemeSet, WeeklyPulse, and pulse.yaml."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Review(BaseModel):
    """Canonical review after normalize + PII scrub (architecture §6.1)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    rating: float = Field(ge=1, le=5)
    title: str | None = None
    text: str
    date: date
    theme_id: str | None = None


class Theme(BaseModel):
    """Single theme within a ThemeSet (architecture §6.2)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    review_ids: list[str]
    signal: float


class ThemeSet(BaseModel):
    """Clustered themes — hard max 5 (architecture §6.2)."""

    model_config = ConfigDict(extra="forbid")

    themes: list[Theme] = Field(min_length=1, max_length=5)


class ThemeSummary(BaseModel):
    """Theme summary embedded in a WeeklyPulse."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    signal: float


class Quote(BaseModel):
    """Verbatim, anonymous quote tied to a review."""

    model_config = ConfigDict(extra="forbid")

    text: str
    review_id: str
    theme_id: str | None = None


class ActionIdea(BaseModel):
    """Concrete next step grounded in themes."""

    model_config = ConfigDict(extra="forbid")

    text: str
    theme_id: str | None = None


class WeeklyPulse(BaseModel):
    """One-page weekly pulse artifact (architecture §6.3)."""

    model_config = ConfigDict(extra="forbid")

    week_of: date
    product: Literal["Groww"] = "Groww"
    top_themes: list[ThemeSummary] = Field(min_length=3, max_length=3)
    quotes: list[Quote] = Field(min_length=3, max_length=3)
    actions: list[ActionIdea] = Field(min_length=3, max_length=3)
    body_markdown: str
    doc_url: str | None = None


# --- pulse.yaml -------------------------------------------------------------


class ProductConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    package_id: str
    locale: str

    @field_validator("package_id")
    @classmethod
    def package_must_be_groww(cls, value: str) -> str:
        if value != "com.nextbillion.groww":
            raise ValueError(
                "product.package_id must be com.nextbillion.groww (EC-CFG-05)"
            )
        return value

    @field_validator("locale")
    @classmethod
    def locale_must_be_en_in(cls, value: str) -> str:
        if value != "en_IN":
            raise ValueError("product.locale must be en_IN (EC-CFG-05)")
        return value


class IngestConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_weeks: int = Field(ge=8, le=12)
    min_reviews: int = Field(default=5, ge=1)
    timezone: str = "Asia/Kolkata"
    max_text_length: int = Field(default=8000, ge=100)


class ThemesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_cluster: int = Field(ge=1, le=5)
    sparse_policy: Literal["allow_fewer", "abort"] = "allow_fewer"
    ban_misc_in_top: bool = True


class PulseSectionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    top_themes: Literal[3] = 3
    quote_count: Literal[3] = 3
    action_count: Literal[3] = 3
    max_words: int = Field(ge=1, le=250)


class DeliverMcpConfig(BaseModel):
    """Streamable HTTP MCP binding for reimagined-spoon (architecture §7)."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["http", "stub"] = "http"
    url: str = "http://reimagined-spoon.railway.internal/mcp"
    retries: int = Field(default=2, ge=0, le=5)
    timeout_seconds: int = Field(default=30, ge=5, le=300)


class DeliverConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str = ""
    title: str = "Groww Weekly Review Pulse"
    email_to: str = ""
    mcp: DeliverMcpConfig = Field(default_factory=DeliverMcpConfig)


class PulseConfig(BaseModel):
    """Validated contents of config/pulse.yaml (architecture §10)."""

    model_config = ConfigDict(extra="forbid")

    product: ProductConfig
    ingest: IngestConfig
    themes: ThemesConfig
    pulse: PulseSectionConfig
    deliver: DeliverConfig

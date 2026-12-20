"""Phase 4 end-to-end: load draft + ThemeSet + corpus → validate → persist."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from src.config import load_pulse_config
from src.config.loader import REPO_ROOT
from src.ingest.pipeline import load_processed
from src.schemas.models import (
    ActionIdea,
    PulseConfig,
    Quote,
    Review,
    Theme,
    ThemeSummary,
    WeeklyPulse,
)
from src.synthesize.pipeline import DEFAULT_DRAFT_JSON
from src.themes.pipeline import DEFAULT_THEMES_PATH, load_themes
from src.validate.errors import ValidateError
from src.validate.validator import DraftPulse, ValidationResult, validate_pulse
from src.validate.violations import Violation

DEFAULT_REVIEWS_PATH = REPO_ROOT / "data" / "processed" / "reviews.json"
DEFAULT_VALIDATED_PATH = REPO_ROOT / "data" / "processed" / "pulse_validated.json"


@dataclass
class ValidateRunResult:
    result: ValidationResult
    validated_path: Path
    stats: dict[str, Any] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)


def run_validate(
    *,
    config: PulseConfig | None = None,
    draft_path: Path | str | None = None,
    reviews_path: Path | str | None = None,
    themes_path: Path | str | None = None,
    output_path: Path | str | None = None,
    draft: DraftPulse | WeeklyPulse | None = None,
    reviews: list[Review] | None = None,
    clustered_themes: list[Theme] | None = None,
    top_themes: list[Theme] | None = None,
) -> ValidateRunResult:
    """
    Validate a Phase 3 pulse draft against architecture §8 gates.

    Writes `pulse_validated.json` with deliverable flag + violations.
    Never sets deliverable when violations remain (no force publish).
    """
    cfg = config or load_pulse_config()
    log: list[str] = []

    reviews_file = Path(reviews_path) if reviews_path else DEFAULT_REVIEWS_PATH
    themes_file = Path(themes_path) if themes_path else DEFAULT_THEMES_PATH
    draft_file = Path(draft_path) if draft_path else DEFAULT_DRAFT_JSON
    out_file = Path(output_path) if output_path else DEFAULT_VALIDATED_PATH

    if reviews is None:
        corpus = load_processed(reviews_file)
        log.append(f"load: {len(corpus)} reviews from {reviews_file}")
    else:
        corpus = list(reviews)
        log.append(f"load: {len(corpus)} reviews (in-memory)")

    if clustered_themes is None or top_themes is None:
        theme_set, top = load_themes(themes_file)
        clustered = list(theme_set.themes) if clustered_themes is None else clustered_themes
        top = list(top) if top_themes is None else list(top_themes)
        log.append(
            f"load: clustered={len(clustered)} top={len(top)} from {themes_file}"
        )
    else:
        clustered = list(clustered_themes)
        top = list(top_themes)
        log.append(f"load: clustered={len(clustered)} top={len(top)} (in-memory)")

    if draft is None:
        pulse_draft = load_draft_loose(draft_file)
        log.append(f"load: draft from {draft_file}")
    else:
        pulse_draft = draft if isinstance(draft, DraftPulse) else _weekly_to_draft(draft)
        log.append("load: draft (in-memory)")

    result = validate_pulse(
        pulse_draft,
        clustered_themes=clustered,
        reviews=corpus,
        config=cfg,
        top_themes=top,
    )
    log.extend(result.log)

    write_validated(
        result,
        out_file,
        meta={
            "draft_source": str(draft_file) if draft is None else "in-memory",
            "reviews_source": str(reviews_file),
            "themes_source": str(themes_file),
            "trim_attempts": result.trim_attempts,
            "word_count": result.word_count,
            "log": list(log),
        },
    )
    log.append(
        f"persist: deliverable={result.deliverable} → {out_file} "
        f"violations={len(result.violations)}"
    )

    return ValidateRunResult(
        result=result,
        validated_path=out_file,
        stats={
            "deliverable": result.deliverable,
            "violation_count": len(result.violations),
            "violation_codes": [v.code for v in result.violations],
            "word_count": result.word_count,
            "trim_attempts": result.trim_attempts,
        },
        log=log,
    )


def load_draft_loose(path: Path | str) -> DraftPulse:
    """
    Load pulse_draft.json without enforcing WeeklyPulse count constraints.

    Enables EC-VAL-02 fixtures with wrong quote/action/theme counts.
    """
    draft_file = Path(path)
    if not draft_file.is_file():
        raise ValidateError(f"pulse draft missing: {draft_file}", code="EC-VAL-02")
    payload = json.loads(draft_file.read_text(encoding="utf-8"))
    body = payload.get("pulse", payload)
    if not isinstance(body, dict):
        raise ValidateError("pulse draft payload invalid", code="EC-VAL-02")

    week_raw = body.get("week_of")
    if isinstance(week_raw, str):
        week_of: date | str = date.fromisoformat(week_raw)
    else:
        week_of = week_raw

    return DraftPulse(
        week_of=week_of,
        product=str(body.get("product") or "Groww"),
        top_themes=[ThemeSummary.model_validate(t) for t in body.get("top_themes") or []],
        quotes=[Quote.model_validate(q) for q in body.get("quotes") or []],
        actions=[ActionIdea.model_validate(a) for a in body.get("actions") or []],
        body_markdown=str(body.get("body_markdown") or ""),
        doc_url=body.get("doc_url"),
    )


def write_validated(
    result: ValidationResult,
    path: Path,
    *,
    meta: dict[str, Any] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "deliverable": result.deliverable,
        "violations": [v.model_dump(mode="json") for v in result.violations],
        "pulse": result.pulse.model_dump(mode="json") if result.pulse else None,
        "meta": meta or {},
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_validated(path: Path | str | None = None) -> tuple[bool, WeeklyPulse | None, list[Violation]]:
    validated = Path(path) if path else DEFAULT_VALIDATED_PATH
    if not validated.is_file():
        raise ValidateError(f"validated pulse missing: {validated}", code="EC-VAL-02")
    payload = json.loads(validated.read_text(encoding="utf-8"))
    deliverable = bool(payload.get("deliverable"))
    violations = [Violation.model_validate(v) for v in payload.get("violations") or []]
    pulse_raw = payload.get("pulse")
    pulse = WeeklyPulse.model_validate(pulse_raw) if pulse_raw else None
    if deliverable and pulse is None:
        raise ValidateError(
            "deliverable=true but pulse missing",
            code="EC-VAL-02",
        )
    return deliverable, pulse, violations


def _weekly_to_draft(pulse: WeeklyPulse) -> DraftPulse:
    return DraftPulse(
        week_of=pulse.week_of,
        product=pulse.product,
        top_themes=list(pulse.top_themes),
        quotes=list(pulse.quotes),
        actions=list(pulse.actions),
        body_markdown=pulse.body_markdown,
        doc_url=pulse.doc_url,
    )


__all__ = [
    "ValidateRunResult",
    "run_validate",
    "load_draft_loose",
    "write_validated",
    "load_validated",
]

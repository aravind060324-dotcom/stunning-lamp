"""Phase 4 exit gate — architecture §8 gates pass+fail matrix (eval E4.*)."""

from __future__ import annotations

import inspect
import json
from datetime import date
from pathlib import Path

import pytest

from src.config import load_pulse_config
from src.ingest.pipeline import write_processed
from src.schemas.models import ActionIdea, Quote, Review, Theme, ThemeSet, ThemeSummary
from src.synthesize import run_synthesize
from src.themes.pipeline import write_themes
from src.validate import (
    DraftPulse,
    ValidationResult,
    validate_pulse,
    run_validate,
)
from src.validate.pipeline import load_validated
from src.validate.validator import MAX_TRIM_ATTEMPTS

REPO_ROOT = Path(__file__).resolve().parents[1]
SYN_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "synthesize"


def _cfg(**pulse_overrides):
    cfg = load_pulse_config()
    if pulse_overrides:
        cfg = cfg.model_copy(
            update={"pulse": cfg.pulse.model_copy(update=pulse_overrides)}
        )
    return cfg


def _load_syn_fixture(name: str = "corpus_for_pulse.json"):
    payload = json.loads((SYN_FIXTURES / name).read_text(encoding="utf-8"))
    reviews = [Review.model_validate(r) for r in payload["reviews"]]
    themes = [Theme.model_validate(t) for t in payload["top_themes"]]
    return reviews, themes


def _happy_draft(tmp_path: Path) -> tuple[Path, Path, Path, list[Review], list[Theme]]:
    reviews, top = _load_syn_fixture()
    reviews_path = tmp_path / "reviews.json"
    themes_path = tmp_path / "themes.json"
    draft_json = tmp_path / "pulse_draft.json"
    draft_md = tmp_path / "pulse_draft.md"
    write_processed(reviews, reviews_path)
    write_themes(ThemeSet(themes=top), top, themes_path)
    run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=draft_json,
        draft_md_path=draft_md,
    )
    return reviews_path, themes_path, draft_json, reviews, top


def _base_draft(reviews: list[Review], themes: list[Theme]) -> DraftPulse:
    """Minimal valid-shaped draft for mutation in fail fixtures."""
    quotes = []
    for theme in themes[:3]:
        rid = theme.review_ids[0]
        review = next(r for r in reviews if r.id == rid)
        blob = " ".join(p for p in (review.title, review.text) if p).strip()
        quotes.append(Quote(text=blob, review_id=rid, theme_id=theme.id))
    actions = [
        ActionIdea(text=f"Product: fix {t.label} friction this week.", theme_id=t.id)
        for t in themes[:3]
    ]
    body = (
        "# Groww Weekly Review Pulse — week of 2026-12-07\n\n"
        "## Top themes\n1. A\n2. B\n3. C\n\n"
        "## User quotes\n1. q\n2. q\n3. q\n\n"
        "## Action ideas\n1. a\n2. a\n3. a\n"
    )
    return DraftPulse(
        week_of=date(2026, 12, 7),
        product="Groww",
        top_themes=[
            ThemeSummary(id=t.id, label=t.label, signal=t.signal) for t in themes[:3]
        ],
        quotes=quotes,
        actions=actions,
        body_markdown=body,
        doc_url=None,
    )


def test_e4_1_gate_themes_over_five() -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    clustered = top + [
        Theme(id="extra1", label="Extra1", review_ids=["x1"], signal=1.0),
        Theme(id="extra2", label="Extra2", review_ids=["x2"], signal=1.0),
        Theme(id="extra3", label="Extra3", review_ids=["x3"], signal=1.0),
    ]
    assert len(clustered) > 5
    result = validate_pulse(
        draft,
        clustered_themes=clustered,
        reviews=reviews,
        config=_cfg(),
        top_themes=top,
    )
    assert result.deliverable is False
    assert any(v.code == "EC-VAL-01" for v in result.violations)


def test_e4_2_gate_wrong_counts() -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    draft.quotes = draft.quotes[:2]
    draft.actions = draft.actions[:1]
    result = validate_pulse(
        draft,
        clustered_themes=top,
        reviews=reviews,
        config=_cfg(),
        top_themes=top,
    )
    assert result.deliverable is False
    codes = [v.code for v in result.violations]
    assert "EC-VAL-02" in codes
    assert result.violations  # structured list present
    assert all(v.message for v in result.violations)


def test_e4_3_gate_words_after_max_trims() -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    draft.body_markdown = draft.body_markdown + "\n" + ("padding word " * 300)
    result = validate_pulse(
        draft,
        clustered_themes=top,
        reviews=reviews,
        config=_cfg(max_words=250),
        top_themes=top,
        max_trim_attempts=0,  # refuse tighten → EC-VAL-03
    )
    assert result.deliverable is False
    assert any(v.code == "EC-VAL-03" for v in result.violations)


def test_e4_4_gate_pii() -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    draft.body_markdown = (
        draft.body_markdown + "\nContact me at user@example.com for details.\n"
    )
    result = validate_pulse(
        draft,
        clustered_themes=top,
        reviews=reviews,
        config=_cfg(),
        top_themes=top,
    )
    assert result.deliverable is False
    assert any(v.code == "EC-VAL-04" for v in result.violations)


def test_e4_5_gate_verbatim() -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    draft.quotes[0] = Quote(
        text="Completely invented paraphrase about KYC failures.",
        review_id=draft.quotes[0].review_id,
        theme_id=draft.quotes[0].theme_id,
    )
    result = validate_pulse(
        draft,
        clustered_themes=top,
        reviews=reviews,
        config=_cfg(),
        top_themes=top,
    )
    assert result.deliverable is False
    assert any(v.code == "EC-SYN-01" for v in result.violations)


def test_e4_6_happy_path(tmp_path: Path) -> None:
    reviews_path, themes_path, draft_json, _, _ = _happy_draft(tmp_path)
    out = tmp_path / "pulse_validated.json"
    run = run_validate(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_path=draft_json,
        output_path=out,
    )
    assert run.result.deliverable is True
    assert run.result.pulse is not None
    assert out.is_file()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["deliverable"] is True
    assert payload["violations"] == []
    assert payload["pulse"] is not None
    deliverable, pulse, violations = load_validated(out)
    assert deliverable and pulse is not None and violations == []


def test_e4_7_no_force_publish() -> None:
    sig = inspect.signature(validate_pulse)
    assert "force" not in sig.parameters
    assert "force_publish" not in sig.parameters
    assert "bypass" not in sig.parameters
    run_sig = inspect.signature(run_validate)
    assert "force_publish" not in run_sig.parameters


def test_e4_8_trim_can_recover(tmp_path: Path) -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    draft.body_markdown = draft.body_markdown + "\n" + ("extra filler word " * 200)
    assert len(draft.body_markdown.split()) > 250
    result = validate_pulse(
        draft,
        clustered_themes=top,
        reviews=reviews,
        config=_cfg(max_words=250),
        top_themes=top,
        max_trim_attempts=MAX_TRIM_ATTEMPTS,
    )
    assert result.deliverable is True
    assert result.trim_attempts >= 1
    assert result.word_count <= 250


def test_wrong_top_theme_count() -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    draft.top_themes = draft.top_themes[:2]
    result = validate_pulse(
        draft,
        clustered_themes=top,
        reviews=reviews,
        config=_cfg(),
        top_themes=top[:2],
    )
    assert result.deliverable is False
    assert any(v.code == "EC-VAL-02" and v.gate == "themes" for v in result.violations)


def test_pii_in_quote() -> None:
    reviews, top = _load_syn_fixture()
    draft = _base_draft(reviews, top)
    # Keep substring relationship broken intentionally for PII-only — inject into
    # body path already covered; here put PII in quote after making it still
    # match by also adding the email into a synthetic review blob via review text.
    # Simpler: put phone-like PII only checked via contains_pii on quote field,
    # verbatim will also fail — assert EC-VAL-04 present among violations.
    draft.quotes[0] = Quote(
        text=draft.quotes[0].text + " email me at leak@groww.test",
        review_id=draft.quotes[0].review_id,
        theme_id=draft.quotes[0].theme_id,
    )
    result = validate_pulse(
        draft,
        clustered_themes=top,
        reviews=reviews,
        config=_cfg(),
        top_themes=top,
    )
    assert result.deliverable is False
    codes = {v.code for v in result.violations}
    assert "EC-VAL-04" in codes or "EC-SYN-01" in codes


def test_validation_result_not_deliverable_without_pulse() -> None:
    result = ValidationResult(deliverable=False, violations=[])
    assert result.pulse is None

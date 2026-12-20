"""Phase 3 exit gate — 3 quotes, 3 actions, verbatim, word budget (eval E3.*)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from src.config import load_pulse_config
from src.ingest.pipeline import write_processed
from src.schemas.models import Quote, Review, Theme, WeeklyPulse
from src.synthesize import SynthesizeError, run_synthesize
from src.synthesize.composer import compose_pulse, escape_plain, word_count
from src.synthesize.quotes import assert_verbatim, select_quotes
from src.themes.pipeline import write_themes

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "synthesize"


def _load_fixture(name: str) -> tuple[list[Review], list[Theme]]:
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    reviews = [Review.model_validate(r) for r in payload["reviews"]]
    themes = [Theme.model_validate(t) for t in payload["top_themes"]]
    return reviews, themes


def _seed_processed(
    tmp_path: Path,
    name: str = "corpus_for_pulse.json",
) -> tuple[Path, Path, list[Review], list[Theme]]:
    reviews, top = _load_fixture(name)
    reviews_path = tmp_path / "reviews.json"
    themes_path = tmp_path / "themes.json"
    write_processed(reviews, reviews_path, meta={"fixture": name})
    # Full ThemeSet can equal top themes for these fixtures
    from src.schemas.models import ThemeSet

    write_themes(ThemeSet(themes=top), top, themes_path, meta={"fixture": name})
    return reviews_path, themes_path, reviews, top


def test_e3_1_quotes_count(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(tmp_path)
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    assert len(result.pulse.quotes) == 3


def test_e3_2_verbatim(tmp_path: Path) -> None:
    reviews_path, themes_path, reviews, _ = _seed_processed(tmp_path)
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    blobs = {
        r.id: " ".join(p for p in (r.title, r.text) if p).strip() for r in reviews
    }
    for quote in result.pulse.quotes:
        assert quote.text in blobs[quote.review_id]


def test_e3_3_paraphrase_rejected() -> None:
    reviews, themes = _load_fixture("corpus_for_pulse.json")
    fake = [
        Quote(
            text="Users report persistent KYC verification failures overall.",
            review_id="k1",
            theme_id="kyc",
        ),
        Quote(
            text="Payment issues frustrate buyers repeatedly.",
            review_id="p1",
            theme_id="payments",
        ),
        Quote(
            text="Withdrawals feel slow and opaque.",
            review_id="w1",
            theme_id="withdrawals",
        ),
    ]
    with pytest.raises(SynthesizeError) as exc_info:
        assert_verbatim(fake, reviews)
    assert exc_info.value.code == "EC-SYN-01"


def test_e3_4_actions_count(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(tmp_path)
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    assert len(result.pulse.actions) == 3


def test_e3_5_action_grounding(tmp_path: Path) -> None:
    reviews_path, themes_path, _, top = _seed_processed(tmp_path)
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    top_ids = {t.id for t in top}
    for action in result.pulse.actions:
        assert action.theme_id in top_ids


def test_e3_6_sections(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(tmp_path)
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    body = result.pulse.body_markdown.lower()
    assert "top themes" in body
    assert "user quotes" in body
    assert "action ideas" in body


def test_e3_7_word_budget(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(tmp_path)
    cfg = load_pulse_config()
    result = run_synthesize(
        config=cfg,
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    assert word_count(result.pulse.body_markdown) <= cfg.pulse.max_words


def test_e3_8_weekly_pulse_shape(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(tmp_path)
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    WeeklyPulse.model_validate(result.pulse.model_dump())
    assert result.pulse.product == "Groww"
    assert len(result.pulse.top_themes) == 3


def test_e3_9_draft_files(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(tmp_path)
    json_path = tmp_path / "pulse_draft.json"
    md_path = tmp_path / "pulse_draft.md"
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=json_path,
        draft_md_path=md_path,
    )
    assert json_path.is_file() and md_path.is_file()
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert "pulse" in payload
    assert md_path.read_text(encoding="utf-8").strip() == result.pulse.body_markdown.strip()


def test_e3_10_quote_diversity(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(tmp_path)
    result = run_synthesize(
        reviews_path=reviews_path,
        themes_path=themes_path,
        draft_json_path=tmp_path / "pulse_draft.json",
        draft_md_path=tmp_path / "pulse_draft.md",
    )
    theme_ids = {q.theme_id for q in result.pulse.quotes}
    assert len(theme_ids) > 1


def test_e3_thin_quotes_abort(tmp_path: Path) -> None:
    reviews_path, themes_path, _, _ = _seed_processed(
        tmp_path, "EC-SYN-02_thin_quotes.json"
    )
    with pytest.raises(SynthesizeError) as exc_info:
        run_synthesize(
            reviews_path=reviews_path,
            themes_path=themes_path,
            draft_json_path=tmp_path / "pulse_draft.json",
            draft_md_path=tmp_path / "pulse_draft.md",
        )
    assert exc_info.value.code == "EC-SYN-02"


def test_escape_plain_markdown() -> None:
    assert "\\*" in escape_plain("wow *bold*")
    assert "\\_" in escape_plain("a_b")


def test_select_quotes_prefers_one_per_theme() -> None:
    reviews, themes = _load_fixture("corpus_for_pulse.json")
    quotes = select_quotes(reviews, themes, quote_count=3)
    assert len(quotes) == 3
    assert len({q.theme_id for q in quotes}) == 3


def test_compose_requires_three() -> None:
    reviews, themes = _load_fixture("corpus_for_pulse.json")
    quotes = select_quotes(reviews, themes, quote_count=3)
    from src.synthesize.actions import ideate_actions

    actions = ideate_actions(themes, action_count=3)
    pulse = compose_pulse(
        top_themes=themes,
        quotes=quotes,
        actions=actions,
        week_of=date(2026, 12, 8),
        max_words=250,
    )
    assert word_count(pulse.body_markdown) <= 250

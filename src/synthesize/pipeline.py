"""Phase 3 end-to-end: quotes → actions → compose → persist pulse draft."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from src.config import load_pulse_config
from src.config.loader import REPO_ROOT
from src.ingest.pipeline import load_processed
from src.schemas.models import PulseConfig, Review, Theme, WeeklyPulse
from src.synthesize.actions import ideate_actions
from src.synthesize.composer import compose_pulse, word_count
from src.synthesize.errors import SynthesizeError
from src.synthesize.quotes import assert_verbatim, select_quotes
from src.themes.pipeline import DEFAULT_THEMES_PATH, load_themes

DEFAULT_REVIEWS_PATH = REPO_ROOT / "data" / "processed" / "reviews.json"
DEFAULT_DRAFT_JSON = REPO_ROOT / "data" / "processed" / "pulse_draft.json"
DEFAULT_DRAFT_MD = REPO_ROOT / "data" / "processed" / "pulse_draft.md"


@dataclass
class SynthesizeResult:
    pulse: WeeklyPulse
    top_themes: list[Theme]
    reviews: list[Review]
    draft_json_path: Path
    draft_md_path: Path
    stats: dict[str, Any] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)


def run_synthesize(
    *,
    config: PulseConfig | None = None,
    reviews_path: Path | str | None = None,
    themes_path: Path | str | None = None,
    draft_json_path: Path | str | None = None,
    draft_md_path: Path | str | None = None,
    reviews: list[Review] | None = None,
    top_themes: list[Theme] | None = None,
    week_of: date | None = None,
) -> SynthesizeResult:
    """
    Produce a WeeklyPulse draft from ThemeSet top themes + scrubbed corpus.

    Writes `pulse_draft.json` and `pulse_draft.md` under data/processed/.
    """
    cfg = config or load_pulse_config()
    log: list[str] = []

    reviews_file = Path(reviews_path) if reviews_path else DEFAULT_REVIEWS_PATH
    themes_file = Path(themes_path) if themes_path else DEFAULT_THEMES_PATH
    json_out = Path(draft_json_path) if draft_json_path else DEFAULT_DRAFT_JSON
    md_out = Path(draft_md_path) if draft_md_path else DEFAULT_DRAFT_MD

    if reviews is None:
        corpus = load_processed(reviews_file)
        log.append(f"load: {len(corpus)} reviews from {reviews_file}")
    else:
        corpus = list(reviews)
        log.append(f"load: {len(corpus)} reviews (in-memory)")

    if not corpus:
        raise SynthesizeError("empty processed corpus", code="EC-SYN-02")

    if top_themes is None:
        _theme_set, top = load_themes(themes_file)
        log.append(f"load: {len(top)} top themes from {themes_file}")
    else:
        top = list(top_themes)
        log.append(f"load: {len(top)} top themes (in-memory)")

    need = cfg.pulse.top_themes
    if len(top) != need:
        raise SynthesizeError(
            f"need exactly {need} top themes for pulse; got {len(top)} "
            "(run Phase 2 with enough themes or sparse_policy=abort)",
            code="EC-SYN-08",
        )

    quotes = select_quotes(
        corpus,
        top,
        quote_count=cfg.pulse.quote_count,
    )
    assert_verbatim(quotes, corpus)
    log.append(
        "quotes: "
        + ", ".join(f"{q.theme_id}:{q.review_id}" for q in quotes)
    )

    actions = ideate_actions(top, action_count=cfg.pulse.action_count)
    log.append(
        "actions: "
        + ", ".join(f"{a.theme_id}" for a in actions)
    )

    pulse = compose_pulse(
        top_themes=top,
        quotes=quotes,
        actions=actions,
        product=cfg.product.name,
        week_of=week_of,
        max_words=cfg.pulse.max_words,
        review_dates=[r.date for r in corpus],
    )
    words = word_count(pulse.body_markdown)
    log.append(f"compose: words={words} budget={cfg.pulse.max_words}")

    write_pulse_draft(pulse, json_out, md_out, meta={
        "reviews_source": str(reviews_file),
        "themes_source": str(themes_file),
        "word_count": words,
        "max_words": cfg.pulse.max_words,
        "log": list(log),
    })
    log.append(f"persist: {json_out}")
    log.append(f"persist: {md_out}")

    return SynthesizeResult(
        pulse=pulse,
        top_themes=top,
        reviews=corpus,
        draft_json_path=json_out,
        draft_md_path=md_out,
        stats={
            "quote_count": len(pulse.quotes),
            "action_count": len(pulse.actions),
            "theme_count": len(pulse.top_themes),
            "word_count": words,
            "quote_theme_ids": [q.theme_id for q in pulse.quotes],
            "action_theme_ids": [a.theme_id for a in pulse.actions],
        },
        log=log,
    )


def write_pulse_draft(
    pulse: WeeklyPulse,
    json_path: Path,
    md_path: Path,
    *,
    meta: dict[str, Any] | None = None,
) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "generated_at": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "meta": meta or {},
        "pulse": pulse.model_dump(mode="json"),
    }
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(pulse.body_markdown.rstrip() + "\n", encoding="utf-8")


def load_pulse_draft(path: Path | str | None = None) -> WeeklyPulse:
    draft = Path(path) if path else DEFAULT_DRAFT_JSON
    if not draft.is_file():
        raise SynthesizeError(f"pulse draft missing: {draft}", code="EC-SYN-08")
    payload = json.loads(draft.read_text(encoding="utf-8"))
    body = payload.get("pulse", payload)
    return WeeklyPulse.model_validate(body)

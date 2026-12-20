"""PulseComposer — assemble ≤250-word WeeklyPulse body (Phase 3 Block C)."""

from __future__ import annotations

import re
from datetime import date, timedelta

from src.schemas.models import ActionIdea, Quote, Theme, ThemeSummary, WeeklyPulse
from src.synthesize.errors import SynthesizeError

_MD_ESCAPE = re.compile(r"([\\`*_{}\[\]()#+.!|-])")
_WORD_RE = re.compile(r"\S+")
_MAX_TRIM_ATTEMPTS = 5


def compose_pulse(
    *,
    top_themes: list[Theme],
    quotes: list[Quote],
    actions: list[ActionIdea],
    product: str = "Groww",
    week_of: date | None = None,
    max_words: int = 250,
    review_dates: list[date] | None = None,
) -> WeeklyPulse:
    """
    Build WeeklyPulse with scannable sections and a word-budget trim loop.

    Requires exactly 3 themes, quotes, and actions for the pulse contract.
    """
    if len(top_themes) != 3:
        raise SynthesizeError(
            f"pulse requires exactly 3 top themes; got {len(top_themes)}",
            code="EC-SYN-08",
        )
    if len(quotes) != 3:
        raise SynthesizeError(
            f"pulse requires exactly 3 quotes; got {len(quotes)}",
            code="EC-SYN-02",
        )
    if len(actions) != 3:
        raise SynthesizeError(
            f"pulse requires exactly 3 actions; got {len(actions)}",
            code="EC-SYN-08",
        )

    week = week_of or _week_of(review_dates)
    summaries = [
        ThemeSummary(id=t.id, label=t.label, signal=t.signal) for t in top_themes
    ]

    detail_level = 2  # 2 = full blurbs, 1 = short, 0 = labels only
    body = ""
    for attempt in range(_MAX_TRIM_ATTEMPTS + 1):
        body = _render_body(
            product=product,
            week_of=week,
            themes=top_themes,
            quotes=quotes,
            actions=actions,
            detail_level=detail_level,
        )
        if not _sections_present(body):
            raise SynthesizeError(
                "pulse body missing required sections",
                code="EC-SYN-08",
            )
        if word_count(body) <= max_words:
            break
        if attempt >= _MAX_TRIM_ATTEMPTS or detail_level <= 0:
            # Last resort: ultra-compact template
            body = _render_body(
                product=product,
                week_of=week,
                themes=top_themes,
                quotes=quotes,
                actions=actions,
                detail_level=0,
                compact_quotes=True,
            )
            if word_count(body) > max_words:
                raise SynthesizeError(
                    f"body still {word_count(body)} words after trim "
                    f"(budget {max_words})",
                    code="EC-SYN-07",
                )
            break
        detail_level -= 1

    return WeeklyPulse(
        week_of=week,
        product="Groww",
        top_themes=summaries,
        quotes=quotes,
        actions=actions,
        body_markdown=body,
        doc_url=None,
    )


def word_count(text: str) -> int:
    return len(_WORD_RE.findall(text))


def escape_plain(text: str) -> str:
    """Escape markdown metacharacters so quotes render as plain text (EC-SYN-09)."""
    return _MD_ESCAPE.sub(r"\\\1", text)


def _week_of(review_dates: list[date] | None) -> date:
    if review_dates:
        latest = max(review_dates)
    else:
        latest = date.today()
    # Monday of that ISO week
    return latest - timedelta(days=latest.weekday())


def _sections_present(body: str) -> bool:
    lower = body.lower()
    return (
        "top themes" in lower
        and "user quotes" in lower
        and "action ideas" in lower
    )


def _theme_blurb(theme: Theme, detail_level: int) -> str:
    n = len(theme.review_ids)
    if detail_level >= 2:
        return (
            f"**{theme.label}** (signal {theme.signal:.1f}, {n} reviews) — "
            f"persistent user friction in this area."
        )
    if detail_level == 1:
        return f"**{theme.label}** (signal {theme.signal:.1f}, {n} reviews)."
    return f"**{theme.label}** ({theme.signal:.1f})."


def _render_body(
    *,
    product: str,
    week_of: date,
    themes: list[Theme],
    quotes: list[Quote],
    actions: list[ActionIdea],
    detail_level: int,
    compact_quotes: bool = False,
) -> str:
    theme_lines = [
        f"{i}. {_theme_blurb(t, detail_level)}" for i, t in enumerate(themes, start=1)
    ]
    quote_lines = []
    for i, q in enumerate(quotes, start=1):
        text = q.text
        if compact_quotes and len(text) > 80:
            # Keep a verbatim prefix substring for display only
            cut = text[:80]
            if " " in cut:
                cut = cut.rsplit(" ", 1)[0]
            text = cut
        quote_lines.append(f'{i}. "{escape_plain(text)}"')

    action_lines = [f"{i}. {a.text}" for i, a in enumerate(actions, start=1)]

    intro = (
        f"# {product} Weekly Review Pulse — week of {week_of.isoformat()}\n"
        if detail_level >= 1
        else f"# {product} Pulse — {week_of.isoformat()}\n"
    )

    parts = [
        intro.rstrip(),
        "",
        "## Top themes",
        *theme_lines,
        "",
        "## User quotes",
        *quote_lines,
        "",
        "## Action ideas",
        *action_lines,
        "",
    ]
    return "\n".join(parts)

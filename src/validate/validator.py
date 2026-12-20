"""PulseValidator — architecture §8 gates before delivery (Phase 4)."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.privacy.scrubber import contains_pii
from src.schemas.models import (
    ActionIdea,
    PulseConfig,
    Quote,
    Review,
    Theme,
    ThemeSummary,
    WeeklyPulse,
)
from src.synthesize.composer import compose_pulse, word_count
from src.validate.violations import Violation

# Word-budget tighten attempts inside the validator (EC-VAL-03 / EC-SYN-07).
MAX_TRIM_ATTEMPTS = 3


@dataclass
class DraftPulse:
    """
    Permissive pulse shape for gate checks.

    Counts may be wrong — that is what Gate 2 detects (EC-VAL-02).
    """

    week_of: object
    product: str
    top_themes: list[ThemeSummary]
    quotes: list[Quote]
    actions: list[ActionIdea]
    body_markdown: str
    doc_url: str | None = None


@dataclass
class ValidationResult:
    deliverable: bool
    violations: list[Violation] = field(default_factory=list)
    pulse: WeeklyPulse | None = None
    trim_attempts: int = 0
    word_count: int = 0
    log: list[str] = field(default_factory=list)


def validate_pulse(
    draft: DraftPulse | WeeklyPulse,
    *,
    clustered_themes: list[Theme],
    reviews: list[Review],
    config: PulseConfig,
    top_themes: list[Theme] | None = None,
    max_trim_attempts: int = MAX_TRIM_ATTEMPTS,
) -> ValidationResult:
    """
    Run Gates 1–4. Never marks deliverable when any violation remains.

    No force-publish / bypass flag (EC-VAL-06).
    """
    log: list[str] = []
    pulse = _as_draft(draft)
    themes_for_compose = top_themes or _match_top_themes(
        pulse.top_themes, clustered_themes
    )

    # --- Gate 3 may tighten body; re-run remaining checks after ---
    trim_attempts = 0
    words = word_count(pulse.body_markdown)
    max_words = config.pulse.max_words
    if words > max_words:
        log.append(f"words: {words} > {max_words}; attempting tighten")
        pulse, trim_attempts, trim_log = _tighten(
            pulse,
            themes_for_compose=themes_for_compose,
            max_words=max_words,
            max_attempts=max_trim_attempts,
        )
        log.extend(trim_log)
        words = word_count(pulse.body_markdown)

    violations: list[Violation] = []

    # Gate 1 — theme counts (EC-VAL-01)
    max_cluster = config.themes.max_cluster
    clustered_n = len(clustered_themes)
    if clustered_n > max_cluster:
        violations.append(
            Violation(
                code="EC-VAL-01",
                gate="themes",
                message=(
                    f"clustered themes {clustered_n} exceeds max_cluster "
                    f"{max_cluster}"
                ),
            )
        )
    expected_top = config.pulse.top_themes
    if len(pulse.top_themes) != expected_top:
        violations.append(
            Violation(
                code="EC-VAL-02",
                gate="themes",
                message=(
                    f"top_themes count {len(pulse.top_themes)} != {expected_top}"
                ),
            )
        )

    # Gate 2 — quotes + actions counts (EC-VAL-02)
    expected_quotes = config.pulse.quote_count
    expected_actions = config.pulse.action_count
    if len(pulse.quotes) != expected_quotes:
        violations.append(
            Violation(
                code="EC-VAL-02",
                gate="counts",
                message=f"quotes count {len(pulse.quotes)} != {expected_quotes}",
            )
        )
    if len(pulse.actions) != expected_actions:
        violations.append(
            Violation(
                code="EC-VAL-02",
                gate="counts",
                message=(
                    f"actions count {len(pulse.actions)} != {expected_actions}"
                ),
            )
        )

    # Gate 2b — verbatim (EC-SYN-01)
    by_id = {r.id: _corpus_blob(r) for r in reviews}
    for quote in pulse.quotes:
        blob = by_id.get(quote.review_id, "")
        if quote.text not in blob:
            violations.append(
                Violation(
                    code="EC-SYN-01",
                    gate="verbatim",
                    message=(
                        f"quote not a verbatim substring of scrubbed corpus "
                        f"(review_id={quote.review_id!r})"
                    ),
                )
            )

    # Gate 3 — word budget after trims (EC-VAL-03)
    words = word_count(pulse.body_markdown)
    if words > max_words:
        violations.append(
            Violation(
                code="EC-VAL-03",
                gate="words",
                message=(
                    f"body has {words} words after {trim_attempts} trim "
                    f"attempt(s); budget is {max_words}"
                ),
            )
        )

    # Gate 4 — PII on body + quotes (EC-VAL-04); anonymous (EC-SYN-04)
    if contains_pii(pulse.body_markdown):
        violations.append(
            Violation(
                code="EC-VAL-04",
                gate="pii",
                message="PII pattern matched in body_markdown",
            )
        )
    for i, quote in enumerate(pulse.quotes):
        if contains_pii(quote.text):
            violations.append(
                Violation(
                    code="EC-VAL-04",
                    gate="pii",
                    message=f"PII pattern matched in quotes[{i}]",
                )
            )

    log.append(
        f"gates: violations={len(violations)} words={words} "
        f"trims={trim_attempts}"
    )

    if violations:
        return ValidationResult(
            deliverable=False,
            violations=violations,
            pulse=None,
            trim_attempts=trim_attempts,
            word_count=words,
            log=log,
        )

    # Strict WeeklyPulse only when all gates pass
    validated = WeeklyPulse(
        week_of=pulse.week_of,  # type: ignore[arg-type]
        product="Groww",
        top_themes=list(pulse.top_themes),
        quotes=list(pulse.quotes),
        actions=list(pulse.actions),
        body_markdown=pulse.body_markdown,
        doc_url=pulse.doc_url,
    )
    log.append("result: deliverable=true")

    return ValidationResult(
        deliverable=True,
        violations=[],
        pulse=validated,
        trim_attempts=trim_attempts,
        word_count=words,
        log=log,
    )


def _as_draft(pulse: DraftPulse | WeeklyPulse) -> DraftPulse:
    if isinstance(pulse, DraftPulse):
        return DraftPulse(
            week_of=pulse.week_of,
            product=pulse.product,
            top_themes=list(pulse.top_themes),
            quotes=list(pulse.quotes),
            actions=list(pulse.actions),
            body_markdown=pulse.body_markdown,
            doc_url=pulse.doc_url,
        )
    return DraftPulse(
        week_of=pulse.week_of,
        product=pulse.product,
        top_themes=list(pulse.top_themes),
        quotes=list(pulse.quotes),
        actions=list(pulse.actions),
        body_markdown=pulse.body_markdown,
        doc_url=pulse.doc_url,
    )


def _corpus_blob(review: Review) -> str:
    parts = [p for p in (review.title, review.text) if p]
    return " ".join(parts).strip()


def _match_top_themes(
    summaries: list[ThemeSummary],
    clustered: list[Theme],
) -> list[Theme]:
    by_id = {t.id: t for t in clustered}
    matched: list[Theme] = []
    for summary in summaries:
        theme = by_id.get(summary.id)
        if theme is not None:
            matched.append(theme)
        else:
            matched.append(
                Theme(
                    id=summary.id,
                    label=summary.label,
                    review_ids=[],
                    signal=summary.signal,
                )
            )
    return matched


def _tighten(
    pulse: DraftPulse,
    *,
    themes_for_compose: list[Theme],
    max_words: int,
    max_attempts: int,
) -> tuple[DraftPulse, int, list[str]]:
    """Call composer tighten; return updated draft + attempt count."""
    log: list[str] = []
    if len(themes_for_compose) != 3 or len(pulse.quotes) != 3 or len(pulse.actions) != 3:
        log.append("tighten: skipped (need 3 themes/quotes/actions)")
        return pulse, 0, log

    if max_attempts <= 0:
        log.append("tighten: no attempts remaining")
        return pulse, 0, log

    attempts = 0
    current = pulse
    for _ in range(max_attempts):
        attempts += 1
        try:
            rebuilt = compose_pulse(
                top_themes=themes_for_compose,
                quotes=current.quotes,
                actions=current.actions,
                product=current.product or "Groww",
                week_of=current.week_of,  # type: ignore[arg-type]
                max_words=max_words,
            )
        except Exception as exc:  # noqa: BLE001 — surface as failed trim
            log.append(f"tighten: composer failed ({exc})")
            break
        current = DraftPulse(
            week_of=rebuilt.week_of,
            product=rebuilt.product,
            top_themes=list(rebuilt.top_themes),
            quotes=list(rebuilt.quotes),
            actions=list(rebuilt.actions),
            body_markdown=rebuilt.body_markdown,
            doc_url=rebuilt.doc_url,
        )
        words = word_count(current.body_markdown)
        log.append(f"tighten: attempt={attempts} words={words}")
        if words <= max_words:
            break

    return current, attempts, log

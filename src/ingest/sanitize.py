"""Window filter, junk already handled in normalize, and id dedupe (Phase 1 Block C)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from src.ingest.errors import IngestError
from src.schemas.models import Review


@dataclass
class SanitizeStats:
    input_count: int = 0
    outside_window: int = 0
    deduped: int = 0
    kept: int = 0
    window_start: date | None = None
    window_end: date | None = None
    messages: list[str] = field(default_factory=list)


def compute_window(
    *,
    window_weeks: int,
    as_of: date,
) -> tuple[date, date]:
    """Inclusive lookback window ending on as_of (EC-X-05 ops calendar date)."""
    start = as_of - timedelta(weeks=window_weeks)
    return start, as_of


def filter_window(
    reviews: list[Review],
    *,
    window_weeks: int,
    as_of: date,
) -> tuple[list[Review], SanitizeStats]:
    start, end = compute_window(window_weeks=window_weeks, as_of=as_of)
    stats = SanitizeStats(
        input_count=len(reviews),
        window_start=start,
        window_end=end,
    )
    kept = [r for r in reviews if start <= r.date <= end]
    stats.outside_window = len(reviews) - len(kept)
    stats.kept = len(kept)
    stats.messages.append(
        f"window: [{start.isoformat()} .. {end.isoformat()}] "
        f"kept={stats.kept} outside={stats.outside_window}"
    )
    if not kept:
        raise IngestError(
            f"empty window: no reviews between {start.isoformat()} and "
            f"{end.isoformat()} (window_weeks={window_weeks})",
            code="EC-ING-02",
        )
    return kept, stats


def dedupe_by_id(reviews: list[Review]) -> tuple[list[Review], int]:
    """Keep the latest date per id; ties keep the later list occurrence (EC-ING-06)."""
    best: dict[str, Review] = {}
    order: list[str] = []
    for review in reviews:
        existing = best.get(review.id)
        if existing is None:
            best[review.id] = review
            order.append(review.id)
            continue
        if review.date >= existing.date:
            best[review.id] = review
    deduped = len(reviews) - len(best)
    return [best[i] for i in order if i in best], deduped


def assert_min_reviews(reviews: list[Review], *, min_reviews: int) -> None:
    if len(reviews) < min_reviews:
        raise IngestError(
            f"thin corpus: {len(reviews)} usable reviews < min_reviews={min_reviews}",
            code="EC-ING-03",
        )

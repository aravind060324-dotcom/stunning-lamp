"""ThemeClusterer — keyword label + merge to ≤ max_cluster (Phase 2 Block B)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from src.schemas.models import Review, Theme
from src.themes.seeds import (
    GROWW_THEME_SEEDS,
    UNCATEGORIZED_ID,
    UNCATEGORIZED_LABEL,
    ThemeSeed,
)


@dataclass
class ClusterStats:
    assigned: int = 0
    uncategorized: int = 0
    merges: int = 0
    theme_count: int = 0
    messages: list[str] = field(default_factory=list)


def cluster_reviews(
    reviews: list[Review],
    *,
    max_cluster: int = 5,
    seeds: tuple[ThemeSeed, ...] = GROWW_THEME_SEEDS,
) -> tuple[list[Review], list[Theme], ClusterStats]:
    """
    Assign every review a theme_id via keyword seeds, then merge to ≤ max_cluster.

    Deterministic: seed order, stable sorts, no randomness (EC-THM-07).
    """
    if not reviews:
        stats = ClusterStats()
        stats.messages.append("cluster: empty corpus")
        return [], [], stats

    # provisional assignment
    assigned: list[Review] = []
    stats = ClusterStats()
    for review in reviews:
        seed_id, _score = best_seed(review, seeds)
        if seed_id is None:
            seed_id = UNCATEGORIZED_ID
            stats.uncategorized += 1
        assigned.append(review.model_copy(update={"theme_id": seed_id}))
        stats.assigned += 1

    buckets = _bucket(assigned)
    buckets = _merge_to_cap(buckets, max_cluster=max_cluster, seeds=seeds, stats=stats)

    # Rebuild reviews with final theme_id; none may be null (EC-THM-06)
    final_ids: dict[str, str] = {}
    for theme_id, members in buckets.items():
        for r in members:
            final_ids[r.id] = theme_id

    final_reviews: list[Review] = []
    for review in assigned:
        tid = final_ids.get(review.id, UNCATEGORIZED_ID)
        if tid is None:
            tid = UNCATEGORIZED_ID
        final_reviews.append(review.model_copy(update={"theme_id": tid}))

    # Re-bucket after remap (merges may have renamed)
    buckets = _bucket(final_reviews)
    themes = _themes_from_buckets(buckets, seeds=seeds)
    stats.theme_count = len(themes)
    stats.messages.append(
        f"cluster: themes={stats.theme_count} merges={stats.merges} "
        f"uncategorized_hits={stats.uncategorized}"
    )

    if any(r.theme_id is None for r in final_reviews):
        raise AssertionError("null theme_id after cluster (EC-THM-06)")

    return final_reviews, themes, stats


def best_seed(
    review: Review,
    seeds: tuple[ThemeSeed, ...] = GROWW_THEME_SEEDS,
) -> tuple[str | None, int]:
    """Return (seed_id, score) or (None, 0) if no keyword hit."""
    text = f"{review.title or ''} {review.text}".lower()
    best_id: str | None = None
    best_score = 0
    # Stable: on ties, prefer earlier seed in GROWW_THEME_SEEDS order,
    # but only update when score is strictly greater — so first max wins.
    for seed in seeds:
        score = sum(1 for kw in seed.keywords if kw in text)
        if score > best_score:
            best_score = score
            best_id = seed.id
    if best_score <= 0:
        return None, 0
    return best_id, best_score


def compute_signal(reviews: list[Review]) -> float:
    """
    Ranking signal: volume + severity from low ratings.

    signal = count + sum(max(0, 5 - rating))
    """
    if not reviews:
        return 0.0
    severity = sum(max(0.0, 5.0 - float(r.rating)) for r in reviews)
    return float(len(reviews)) + severity


def _bucket(reviews: list[Review]) -> dict[str, list[Review]]:
    buckets: dict[str, list[Review]] = defaultdict(list)
    for review in reviews:
        tid = review.theme_id or UNCATEGORIZED_ID
        buckets[tid].append(review)
    return dict(buckets)


def _merge_to_cap(
    buckets: dict[str, list[Review]],
    *,
    max_cluster: int,
    seeds: tuple[ThemeSeed, ...],
    stats: ClusterStats,
) -> dict[str, list[Review]]:
    """Repeatedly merge lowest-signal theme into nearest remaining (EC-THM-01)."""
    while len(buckets) > max_cluster:
        ordered = sorted(
            buckets.keys(),
            key=lambda tid: (
                compute_signal(buckets[tid]),
                _label_for(tid, seeds).lower(),
                tid,
            ),
        )
        victim = ordered[0]
        target = _nearest_theme(victim, [t for t in ordered if t != victim], seeds)
        buckets[target].extend(buckets.pop(victim))
        stats.merges += 1
    return buckets


def _nearest_theme(
    victim: str,
    candidates: list[str],
    seeds: tuple[ThemeSeed, ...],
) -> str:
    """Pick merge target by keyword overlap; fallback to lexicographically first id."""
    if not candidates:
        return UNCATEGORIZED_ID
    victim_kws = set(_keywords_for(victim, seeds))
    best = candidates[0]
    best_overlap = -1
    for cand in sorted(candidates):  # stable
        overlap = len(victim_kws & set(_keywords_for(cand, seeds)))
        if overlap > best_overlap:
            best_overlap = overlap
            best = cand
    return best


def _keywords_for(theme_id: str, seeds: tuple[ThemeSeed, ...]) -> tuple[str, ...]:
    for seed in seeds:
        if seed.id == theme_id:
            return seed.keywords
    return ()


def _label_for(theme_id: str, seeds: tuple[ThemeSeed, ...]) -> str:
    for seed in seeds:
        if seed.id == theme_id:
            return seed.label
    if theme_id == UNCATEGORIZED_ID:
        return UNCATEGORIZED_LABEL
    return theme_id.replace("_", " ").title()


def _themes_from_buckets(
    buckets: dict[str, list[Review]],
    *,
    seeds: tuple[ThemeSeed, ...],
) -> list[Theme]:
    themes: list[Theme] = []
    for theme_id in sorted(buckets.keys()):
        members = buckets[theme_id]
        # Stable review_ids order: by date then id
        review_ids = [
            r.id
            for r in sorted(members, key=lambda x: (x.date.isoformat(), x.id))
        ]
        themes.append(
            Theme(
                id=theme_id,
                label=_label_for(theme_id, seeds),
                review_ids=review_ids,
                signal=compute_signal(members),
            )
        )
    return themes

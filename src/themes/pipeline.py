"""Phase 2 end-to-end: load processed → cluster → rank → persist ThemeSet."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import load_pulse_config
from src.config.loader import REPO_ROOT
from src.ingest.pipeline import load_processed, write_processed
from src.schemas.models import PulseConfig, Review, Theme, ThemeSet
from src.themes.clusterer import cluster_reviews
from src.themes.errors import ThemeError
from src.themes.ranker import rank_themes

DEFAULT_REVIEWS_PATH = REPO_ROOT / "data" / "processed" / "reviews.json"
DEFAULT_THEMES_PATH = REPO_ROOT / "data" / "processed" / "themes.json"


@dataclass
class ThemeResult:
    theme_set: ThemeSet
    top_themes: list[Theme]
    reviews: list[Review]
    themes_path: Path
    reviews_path: Path
    stats: dict[str, Any] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)


def run_themes(
    *,
    config: PulseConfig | None = None,
    reviews_path: Path | str | None = None,
    themes_path: Path | str | None = None,
    reviews: list[Review] | None = None,
) -> ThemeResult:
    """
    Cluster scrubbed reviews into ≤ max_cluster themes and rank top N.

    Writes `data/processed/themes.json` and updates reviews with theme_id.
    """
    cfg = config or load_pulse_config()
    log: list[str] = []

    reviews_file = Path(reviews_path) if reviews_path else DEFAULT_REVIEWS_PATH
    themes_file = Path(themes_path) if themes_path else DEFAULT_THEMES_PATH

    if reviews is None:
        corpus = load_processed(reviews_file)
        log.append(f"load: {len(corpus)} reviews from {reviews_file}")
    else:
        corpus = list(reviews)
        log.append(f"load: {len(corpus)} reviews (in-memory)")

    if not corpus:
        raise ThemeError("empty processed corpus", code="EC-THM-02")

    # Guard: only Phase 1 processed shape (already Review); refuse raw-looking PII fields
    for review in corpus:
        Review.model_validate(review.model_dump())

    clustered, all_themes, cluster_stats = cluster_reviews(
        corpus,
        max_cluster=cfg.themes.max_cluster,
    )
    log.extend(cluster_stats.messages)

    if not (1 <= len(all_themes) <= cfg.themes.max_cluster):
        raise ThemeError(
            f"theme count {len(all_themes)} outside 1..{cfg.themes.max_cluster}",
            code="EC-THM-01",
        )

    # Recompute ThemeSet with signals already on Theme objects
    theme_set = ThemeSet(themes=all_themes)

    top = rank_themes(
        all_themes,
        top_n=cfg.pulse.top_themes,
        sparse_policy=cfg.themes.sparse_policy,
        ban_misc_in_top=cfg.themes.ban_misc_in_top,
    )
    log.append(
        "rank: "
        + ", ".join(f"{t.label}({t.signal:.1f})" for t in top)
    )

    write_themes(
        theme_set,
        top,
        themes_file,
        meta={
            "reviews_source": str(reviews_file),
            "max_cluster": cfg.themes.max_cluster,
            "sparse_policy": cfg.themes.sparse_policy,
            "top_theme_ids": [t.id for t in top],
            "log": list(log),
        },
    )
    log.append(f"persist: themes → {themes_file}")

    # Update processed reviews with final theme_id (preserve prior meta if any)
    prior_meta = _read_meta(reviews_file)
    prior_meta["themes"] = {
        "themes_path": str(themes_file),
        "theme_count": len(all_themes),
        "top_theme_ids": [t.id for t in top],
    }
    write_processed(clustered, reviews_file, meta=prior_meta)
    log.append(f"persist: updated theme_id on {len(clustered)} reviews → {reviews_file}")

    return ThemeResult(
        theme_set=theme_set,
        top_themes=top,
        reviews=clustered,
        themes_path=themes_file,
        reviews_path=reviews_file,
        stats={
            "theme_count": len(all_themes),
            "merges": cluster_stats.merges,
            "top_theme_ids": [t.id for t in top],
            "uncategorized": cluster_stats.uncategorized,
        },
        log=log,
    )


def write_themes(
    theme_set: ThemeSet,
    top_themes: list[Theme],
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
        "meta": meta or {},
        "theme_set": theme_set.model_dump(mode="json"),
        "top_themes": [t.model_dump(mode="json") for t in top_themes],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_themes(path: Path | str | None = None) -> tuple[ThemeSet, list[Theme]]:
    themes_file = Path(path) if path else DEFAULT_THEMES_PATH
    if not themes_file.is_file():
        raise ThemeError(f"themes file missing: {themes_file}", code="EC-THM-02")
    payload = json.loads(themes_file.read_text(encoding="utf-8"))
    theme_set = ThemeSet.model_validate(payload["theme_set"])
    top = [Theme.model_validate(t) for t in payload.get("top_themes", [])]
    return theme_set, top


def _read_meta(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    meta = payload.get("meta")
    return dict(meta) if isinstance(meta, dict) else {}

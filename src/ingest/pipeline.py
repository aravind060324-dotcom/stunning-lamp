"""Phase 1 end-to-end: import → normalize → window → dedupe → scrub → persist."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from src.config import load_pulse_config
from src.config.loader import REPO_ROOT
from src.ingest.errors import IngestError
from src.ingest.importer import (
    DEFAULT_RAW_DIR,
    assert_package_matches,
    load_export,
    locate_export,
)
from src.ingest.normalizer import NormalizeStats, normalize_rows
from src.ingest.sanitize import (
    SanitizeStats,
    assert_min_reviews,
    dedupe_by_id,
    filter_window,
)
from src.privacy.scrubber import ScrubStats, contains_pii, scrub_reviews
from src.schemas.models import PulseConfig, Review

DEFAULT_PROCESSED_PATH = REPO_ROOT / "data" / "processed" / "reviews.json"


@dataclass
class IngestResult:
    reviews: list[Review]
    source_path: Path
    output_path: Path
    stats: dict[str, Any] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)


def run_ingest(
    *,
    config: PulseConfig | None = None,
    export_path: Path | str | None = None,
    raw_dir: Path | None = None,
    output_path: Path | str | None = None,
    as_of: date | None = None,
) -> IngestResult:
    """
    Execute Phase 1 ingest + sanitize.

    Writes `data/processed/reviews.json` by default.
    """
    cfg = config or load_pulse_config()
    log: list[str] = []

    path = locate_export(raw_dir=raw_dir or DEFAULT_RAW_DIR, path=export_path)
    log.append(f"import: loading {path}")
    export = load_export(path)
    assert_package_matches(
        export,
        expected_package_id=cfg.product.package_id,
        expected_locale=cfg.product.locale,
    )
    log.append(
        f"import: rows={len(export.rows)} "
        f"package_id={export.package_id!r} locale={export.locale!r}"
    )

    reviews, norm_stats = normalize_rows(
        export.rows,
        timezone=cfg.ingest.timezone,
        max_text_length=cfg.ingest.max_text_length,
    )
    log.extend(norm_stats.messages)
    if not reviews:
        raise IngestError(
            "no usable reviews after normalize (all junk/bad date/rating)",
            code="EC-ING-01",
        )

    ops_today = as_of or _today_in_tz(cfg.ingest.timezone)
    windowed, win_stats = filter_window(
        reviews,
        window_weeks=cfg.ingest.window_weeks,
        as_of=ops_today,
    )
    log.extend(win_stats.messages)

    deduped, n_dupes = dedupe_by_id(windowed)
    log.append(f"dedupe: removed={n_dupes} kept={len(deduped)}")
    assert_min_reviews(deduped, min_reviews=cfg.ingest.min_reviews)

    scrubbed, scrub_stats = scrub_reviews(deduped)
    log.extend(scrub_stats.messages)
    assert_min_reviews(scrubbed, min_reviews=cfg.ingest.min_reviews)

    # Schema validation (already Review models) + PII smoke
    for review in scrubbed:
        Review.model_validate(review.model_dump())
        if contains_pii(review.title) or contains_pii(review.text):
            raise IngestError(
                f"PII still present after scrub in review id={review.id}",
                code="EC-PII-01",
            )

    out = Path(output_path) if output_path is not None else DEFAULT_PROCESSED_PATH
    write_processed(scrubbed, out, meta=_build_meta(path, cfg, win_stats, log))
    log.append(f"persist: wrote {len(scrubbed)} reviews → {out}")

    stats = {
        "normalize": _stats_dict(norm_stats),
        "window": _stats_dict(win_stats),
        "deduped": n_dupes,
        "scrub": _stats_dict(scrub_stats),
        "kept": len(scrubbed),
        "as_of": ops_today.isoformat(),
    }
    return IngestResult(
        reviews=scrubbed,
        source_path=path,
        output_path=out,
        stats=stats,
        log=log,
    )


def write_processed(
    reviews: list[Review],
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
        "count": len(reviews),
        "meta": meta or {},
        "reviews": [r.model_dump(mode="json") for r in reviews],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_processed(path: Path | str | None = None) -> list[Review]:
    processed = Path(path) if path is not None else DEFAULT_PROCESSED_PATH
    if not processed.is_file():
        raise IngestError(
            f"processed corpus missing: {processed}",
            code="EC-ING-01",
        )
    payload = json.loads(processed.read_text(encoding="utf-8"))
    rows = payload.get("reviews", payload if isinstance(payload, list) else [])
    return [Review.model_validate(row) for row in rows]


def _today_in_tz(timezone: str) -> date:
    return datetime.now(ZoneInfo(timezone)).date()


def _build_meta(
    source: Path,
    cfg: PulseConfig,
    win_stats: SanitizeStats,
    log: list[str],
) -> dict[str, Any]:
    return {
        "source": str(source),
        "package_id": cfg.product.package_id,
        "locale": cfg.product.locale,
        "window_weeks": cfg.ingest.window_weeks,
        "window_start": win_stats.window_start.isoformat()
        if win_stats.window_start
        else None,
        "window_end": win_stats.window_end.isoformat()
        if win_stats.window_end
        else None,
        "log": list(log),
    }


def _stats_dict(stats: NormalizeStats | SanitizeStats | ScrubStats) -> dict[str, Any]:
    data = asdict(stats)
    data.pop("messages", None)
    # stringify dates
    for key, value in list(data.items()):
        if isinstance(value, date):
            data[key] = value.isoformat()
    return data

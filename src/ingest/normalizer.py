"""ReviewNormalizer — map export rows to canonical Review fields (Phase 1 Block B)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from src.ingest.errors import IngestError
from src.schemas.models import Review

ID_ALIASES = ("id", "reviewid", "review_id", "reviewId")
RATING_ALIASES = ("rating", "starrating", "star_rating", "score", "stars")
TITLE_ALIASES = ("title", "reviewtitle", "review_title", "heading")
TEXT_ALIASES = (
    "text",
    "content",
    "body",
    "review",
    "reviewtext",
    "review_text",
    "comment",
)
DATE_ALIASES = (
    "date",
    "at",
    "reviewdate",
    "review_date",
    "created_at",
    "createdat",
    "submittedat",
    "submitted_at",
    "timestamp",
)

EMOJI_ONLY_RE = re.compile(
    r"^[\s"
    r"\U0001F300-\U0001F9FF"
    r"\U00002600-\U000027BF"
    r"\U0001FA00-\U0001FAFF"
    r"\U0000FE0F"
    r"\U0000200D"
    r"]+$",
    re.UNICODE,
)


@dataclass
class NormalizeStats:
    input_rows: int = 0
    kept: int = 0
    dropped_unparseable_date: int = 0
    dropped_bad_rating: int = 0
    rating_out_of_range_coerced: int = 0
    dropped_junk: int = 0
    messages: list[str] = field(default_factory=list)


def normalize_rows(
    rows: list[dict[str, Any]],
    *,
    timezone: str = "Asia/Kolkata",
    max_text_length: int = 8000,
) -> tuple[list[Review], NormalizeStats]:
    """
    Map raw export dicts → Review models.

    Required columns (by alias): text-or-title content, date, rating.
    """
    if not rows:
        raise IngestError("no reviews in export", code="EC-ING-01")

    sample_keys = {_norm_key(k) for k in rows[0]}
    _assert_required_columns(sample_keys)

    tz = ZoneInfo(timezone)
    stats = NormalizeStats(input_rows=len(rows))
    out: list[Review] = []

    for row in rows:
        title = _pick_str(row, TITLE_ALIASES)
        text = _pick_str(row, TEXT_ALIASES) or ""
        if _is_junk(title, text):
            stats.dropped_junk += 1
            continue

        raw_date = _pick_raw(row, DATE_ALIASES)
        parsed_date = parse_review_date(raw_date, tz=tz)
        if parsed_date is None:
            stats.dropped_unparseable_date += 1
            continue

        rating, coerced, bad = coerce_rating(_pick_raw(row, RATING_ALIASES))
        if bad:
            stats.dropped_bad_rating += 1
            continue
        if coerced:
            stats.rating_out_of_range_coerced += 1

        export_id = _pick_str(row, ID_ALIASES)
        review_id = export_id or stable_content_id(text or title or "", parsed_date)

        if len(text) > max_text_length:
            text = text[:max_text_length]

        out.append(
            Review(
                id=review_id,
                rating=rating,
                title=title if title else None,
                text=text,
                date=parsed_date,
                theme_id=None,
            )
        )

    stats.kept = len(out)
    stats.messages.append(
        f"normalize: kept={stats.kept} "
        f"junk={stats.dropped_junk} "
        f"bad_date={stats.dropped_unparseable_date} "
        f"bad_rating={stats.dropped_bad_rating} "
        f"rating_coerced={stats.rating_out_of_range_coerced}"
    )
    return out, stats


def parse_review_date(value: Any, *, tz: ZoneInfo) -> date | None:
    """Parse mixed date/datetime strings to a calendar date in the ops timezone."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=tz)
        return value.astimezone(tz).date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        # Treat large numbers as unix seconds/millis.
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=tz).date()
        except (OverflowError, OSError, ValueError):
            return None

    text = str(value).strip()
    if not text:
        return None

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None

    try:
        cleaned = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return dt.astimezone(tz).date()
    except ValueError:
        pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%Y/%m/%d",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=tz).date()
        except ValueError:
            continue
    return None


def coerce_rating(value: Any) -> tuple[float, bool, bool]:
    """
    Return (rating, coerced, bad).

    Out-of-range numeric values are clamped into 1..5 and marked coerced.
    Non-numeric / missing → bad.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return 0.0, False, True
    try:
        rating = float(value)
    except (TypeError, ValueError):
        return 0.0, False, True
    if rating != rating:  # NaN
        return 0.0, False, True
    if 1.0 <= rating <= 5.0:
        return rating, False, False
    coerced = max(1.0, min(5.0, rating))
    return coerced, True, False


def stable_content_id(text: str, review_date: date) -> str:
    digest = hashlib.sha256(f"{text}|{review_date.isoformat()}".encode("utf-8"))
    return digest.hexdigest()[:16]


def _assert_required_columns(keys: set[str]) -> None:
    has_textish = bool(keys & {_norm_key(a) for a in (*TEXT_ALIASES, *TITLE_ALIASES)})
    has_date = bool(keys & {_norm_key(a) for a in DATE_ALIASES})
    has_rating = bool(keys & {_norm_key(a) for a in RATING_ALIASES})
    missing: list[str] = []
    if not has_textish:
        missing.append("text|title")
    if not has_date:
        missing.append("date")
    if not has_rating:
        missing.append("rating")
    if missing:
        raise IngestError(
            f"missing required columns: {', '.join(missing)}; "
            f"found keys={sorted(keys)}",
            code="EC-ING-04",
        )


def _is_junk(title: str | None, text: str) -> bool:
    title_s = (title or "").strip()
    text_s = (text or "").strip()
    if not title_s and not text_s:
        return True
    combined = f"{title_s} {text_s}".strip()
    if EMOJI_ONLY_RE.match(combined):
        return True
    return False


def _norm_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())


def _key_map(row: dict[str, Any]) -> dict[str, Any]:
    return {_norm_key(k): v for k, v in row.items()}


def _pick_raw(row: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    mapped = _key_map(row)
    for alias in aliases:
        key = _norm_key(alias)
        if key in mapped and mapped[key] not in (None, ""):
            return mapped[key]
    return None


def _pick_str(row: dict[str, Any], aliases: tuple[str, ...]) -> str | None:
    value = _pick_raw(row, aliases)
    if value is None:
        return None
    text = str(value).strip()
    return text or None

"""PiiScrubber — redact identifiers from title + text (Phase 1 Block D)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.schemas.models import Review

REDACTED = "[REDACTED]"

# Emails
EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)

# Phones: +91 / 10-digit IN style / general international-ish
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?91[\s-]*)?(?:\d[\s-]*){10}(?!\w)"
    r"|(?<!\w)\+\d{1,3}[\s-]?(?:\d[\s-]?){7,14}(?!\w)"
)

# @handles / contact-me patterns (EC-PII-02)
HANDLE_RE = re.compile(
    r"(?i)\b(?:contact\s*me|whatsapp|telegram|dm\s*me)\b\s*[@:]?\s*"
    r"[A-Za-z0-9._-]{2,}"
    r"|@[A-Za-z0-9_]{2,30}\b"
)

# Device / order-like ids (EC-PII-03) — require a digit so plain words
# like "ref lookup" / "order status" are not false positives (EC-VAL-05).
DEVICE_ORDER_RE = re.compile(
    r"(?i)\b(?:device|imei|android|order|txn|transaction|ref)[\s#:_-]*"
    r"(?=[A-Z0-9-]*\d)[A-Z0-9-]{6,}\b"
    r"|\b[A-F0-9]{8}(?:-[A-F0-9]{4}){3}-[A-F0-9]{12}\b"
)

PATTERNS: tuple[re.Pattern[str], ...] = (
    EMAIL_RE,
    PHONE_RE,
    HANDLE_RE,
    DEVICE_ORDER_RE,
)


@dataclass
class ScrubStats:
    reviews_in: int = 0
    scrub_hits: int = 0
    fields_scrubbed: int = 0
    dropped_empty: int = 0
    kept: int = 0
    messages: list[str] = field(default_factory=list)


def scrub_text(value: str | None) -> tuple[str | None, int]:
    """Return scrubbed text and hit count."""
    if value is None:
        return None, 0
    hits = 0
    out = value
    for pattern in PATTERNS:
        out, n = pattern.subn(REDACTED, out)
        hits += n
    return out, hits


def contains_pii(value: str | None) -> bool:
    """True if any scrub pattern still matches (validator / smoke helper)."""
    if not value:
        return False
    return any(p.search(value) for p in PATTERNS)


def scrub_reviews(reviews: list[Review]) -> tuple[list[Review], ScrubStats]:
    """Scrub title+text; drop reviews emptied by scrub (EC-PII-05)."""
    stats = ScrubStats(reviews_in=len(reviews))
    kept: list[Review] = []

    for review in reviews:
        title, title_hits = scrub_text(review.title)
        text, text_hits = scrub_text(review.text)
        hits = title_hits + text_hits
        stats.scrub_hits += hits
        if hits:
            stats.fields_scrubbed += int(title_hits > 0) + int(text_hits > 0)

        title_s = (title or "").strip() or None
        text_s = (text or "").strip()
        if not title_s and not text_s:
            stats.dropped_empty += 1
            continue

        kept.append(
            review.model_copy(
                update={
                    "title": title_s,
                    "text": text_s or title_s or "",
                }
            )
        )

    stats.kept = len(kept)
    stats.messages.append(
        f"pii: hits={stats.scrub_hits} fields={stats.fields_scrubbed} "
        f"dropped_empty={stats.dropped_empty} kept={stats.kept}"
    )
    return kept, stats

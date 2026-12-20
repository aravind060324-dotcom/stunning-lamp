"""QuoteSelector — 3 verbatim, theme-tied snippets (Phase 3 Block A)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.privacy.scrubber import contains_pii
from src.schemas.models import Quote, Review, Theme
from src.synthesize.errors import SynthesizeError

# Prefer readable snippets; still must be contiguous substrings of scrubbed text.
_MIN_SNIPPET = 12
_MAX_SNIPPET = 140
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class _Candidate:
    text: str
    review_id: str
    theme_id: str
    rating: float
    length: int


def select_quotes(
    reviews: list[Review],
    top_themes: list[Theme],
    *,
    quote_count: int = 3,
) -> list[Quote]:
    """
    Pick `quote_count` verbatim snippets, preferring one per top theme (EC-SYN-03).

    Never invents wording (EC-SYN-01). Aborts if fewer than quote_count usable
    quotes (EC-SYN-02).
    """
    if quote_count <= 0:
        raise SynthesizeError("quote_count must be positive", code="EC-SYN-02")

    by_id = {r.id: r for r in reviews}
    corpus_blobs = {r.id: _corpus_blob(r) for r in reviews}

    # Per-theme ranked candidates
    per_theme: dict[str, list[_Candidate]] = {}
    for theme in top_themes:
        cands: list[_Candidate] = []
        for rid in theme.review_ids:
            review = by_id.get(rid)
            if review is None:
                continue
            blob = corpus_blobs[rid]
            snippet = _best_snippet(blob)
            if snippet is None:
                continue
            if contains_pii(snippet):
                continue
            if snippet not in blob:
                continue  # EC-SYN-01 guard
            cands.append(
                _Candidate(
                    text=snippet,
                    review_id=rid,
                    theme_id=theme.id,
                    rating=review.rating,
                    length=len(snippet),
                )
            )
        cands.sort(key=_candidate_sort_key)
        per_theme[theme.id] = cands

    selected: list[_Candidate] = []
    used_reviews: set[str] = set()
    used_texts: set[str] = set()

    # Pass 1 — one best quote per top theme (diversity)
    for theme in top_themes:
        if len(selected) >= quote_count:
            break
        for cand in per_theme.get(theme.id, []):
            if cand.review_id in used_reviews or cand.text in used_texts:
                continue
            selected.append(cand)
            used_reviews.add(cand.review_id)
            used_texts.add(cand.text)
            break

    # Pass 2 — fill from remaining candidates across themes (severity-first)
    if len(selected) < quote_count:
        pool: list[_Candidate] = []
        for theme in top_themes:
            pool.extend(per_theme.get(theme.id, []))
        pool.sort(key=_candidate_sort_key)
        for cand in pool:
            if len(selected) >= quote_count:
                break
            if cand.review_id in used_reviews or cand.text in used_texts:
                continue
            selected.append(cand)
            used_reviews.add(cand.review_id)
            used_texts.add(cand.text)

    if len(selected) < quote_count:
        raise SynthesizeError(
            f"only {len(selected)} usable verbatim quotes; need {quote_count} "
            "(do not invent quotes)",
            code="EC-SYN-02",
        )

    quotes: list[Quote] = []
    for cand in selected[:quote_count]:
        blob = corpus_blobs[cand.review_id]
        if cand.text not in blob:
            raise SynthesizeError(
                f"quote not a substring of scrubbed corpus (review {cand.review_id})",
                code="EC-SYN-01",
            )
        quotes.append(
            Quote(text=cand.text, review_id=cand.review_id, theme_id=cand.theme_id)
        )

    return quotes


def assert_verbatim(quotes: list[Quote], reviews: list[Review]) -> None:
    """Fail closed if any quote is not a substring of scrubbed corpus text."""
    blobs = {r.id: _corpus_blob(r) for r in reviews}
    for quote in quotes:
        blob = blobs.get(quote.review_id, "")
        if quote.text not in blob:
            raise SynthesizeError(
                f"paraphrase/invented quote rejected (review {quote.review_id})",
                code="EC-SYN-01",
            )


def _corpus_blob(review: Review) -> str:
    """Canonical scrubbed surface used for substring checks."""
    parts = [p for p in (review.title, review.text) if p]
    return " ".join(parts).strip()


def _best_snippet(blob: str) -> str | None:
    """Choose a contiguous verbatim snippet from the scrubbed blob."""
    text = " ".join(blob.split())
    if len(text) < _MIN_SNIPPET:
        return None

    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    # Prefer a sentence in the sweet length band; else truncate whole blob.
    ranked = sorted(
        sentences,
        key=lambda s: (
            0 if _MIN_SNIPPET <= len(s) <= _MAX_SNIPPET else 1,
            abs(len(s) - 80),
            s.lower(),
        ),
    )
    for sentence in ranked:
        snippet = _fit(sentence)
        if snippet and snippet in text and len(snippet) >= _MIN_SNIPPET:
            return snippet

    snippet = _fit(text)
    if snippet and snippet in text and len(snippet) >= _MIN_SNIPPET:
        return snippet
    return None


def _fit(value: str) -> str:
    value = value.strip()
    if len(value) <= _MAX_SNIPPET:
        return value
    # Truncate on a word boundary so the result remains a contiguous substring
    # when we cut at a space that exists in the original.
    cut = value[:_MAX_SNIPPET]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.strip()


def _candidate_sort_key(cand: _Candidate) -> tuple:
    # Prefer lower ratings (pain), then mid length, then stable ids/text.
    length_penalty = abs(cand.length - 80)
    return (cand.rating, length_penalty, cand.review_id, cand.text.lower())

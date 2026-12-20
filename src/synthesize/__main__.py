"""CLI: python -m src.synthesize [--reviews PATH] [--themes PATH]."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.synthesize.pipeline import run_synthesize


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 3 synthesize weekly pulse draft")
    parser.add_argument(
        "--reviews",
        type=Path,
        default=None,
        help="Processed reviews.json (default data/processed/reviews.json)",
    )
    parser.add_argument(
        "--themes",
        type=Path,
        default=None,
        help="themes.json from Phase 2 (default data/processed/themes.json)",
    )
    parser.add_argument(
        "--draft-json",
        type=Path,
        default=None,
        help="Output pulse_draft.json",
    )
    parser.add_argument(
        "--draft-md",
        type=Path,
        default=None,
        help="Output pulse_draft.md",
    )
    args = parser.parse_args()

    result = run_synthesize(
        reviews_path=args.reviews,
        themes_path=args.themes,
        draft_json_path=args.draft_json,
        draft_md_path=args.draft_md,
    )
    for line in result.log:
        print(line)
    print(
        f"OK: themes={result.stats['theme_count']} "
        f"quotes={result.stats['quote_count']} "
        f"actions={result.stats['action_count']} "
        f"words={result.stats['word_count']} "
        f"→ {result.draft_json_path}"
    )


if __name__ == "__main__":
    main()

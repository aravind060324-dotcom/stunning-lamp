"""CLI: python -m src.themes [--reviews PATH] [--themes PATH]."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.themes.pipeline import run_themes


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 2 theme cluster + rank")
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
        help="Output themes.json (default data/processed/themes.json)",
    )
    args = parser.parse_args()

    result = run_themes(reviews_path=args.reviews, themes_path=args.themes)
    for line in result.log:
        print(line)
    print(
        f"OK: {result.stats['theme_count']} themes, "
        f"top={result.stats['top_theme_ids']} → {result.themes_path}"
    )


if __name__ == "__main__":
    main()

"""CLI: python -m src.ingest [--export PATH] [--as-of YYYY-MM-DD]."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from src.ingest.pipeline import run_ingest


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 1 ingest + sanitize")
    parser.add_argument(
        "--export",
        type=Path,
        default=None,
        help="Public export path (.json/.csv). Default: newest under data/raw/",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Processed output path (default data/processed/reviews.json)",
    )
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=None,
        help="Window end date YYYY-MM-DD (default: today Asia/Kolkata)",
    )
    args = parser.parse_args()

    result = run_ingest(
        export_path=args.export,
        output_path=args.output,
        as_of=args.as_of,
    )
    for line in result.log:
        print(line)
    print(f"OK: {len(result.reviews)} reviews → {result.output_path}")


if __name__ == "__main__":
    main()

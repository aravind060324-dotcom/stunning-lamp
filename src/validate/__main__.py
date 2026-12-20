"""CLI: python -m src.validate [--draft PATH] [--output PATH]."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.validate.pipeline import run_validate


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Phase 4 validate pulse draft (architecture §8 gates)"
    )
    parser.add_argument(
        "--draft",
        type=Path,
        default=None,
        help="pulse_draft.json (default data/processed/pulse_draft.json)",
    )
    parser.add_argument(
        "--reviews",
        type=Path,
        default=None,
        help="Processed reviews.json",
    )
    parser.add_argument(
        "--themes",
        type=Path,
        default=None,
        help="themes.json from Phase 2",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output pulse_validated.json",
    )
    args = parser.parse_args()

    run = run_validate(
        draft_path=args.draft,
        reviews_path=args.reviews,
        themes_path=args.themes,
        output_path=args.output,
    )
    for line in run.log:
        print(line)
    codes = ",".join(run.stats["violation_codes"]) or "-"
    print(
        f"OK: deliverable={run.stats['deliverable']} "
        f"violations={run.stats['violation_count']} [{codes}] "
        f"→ {run.validated_path}"
    )
    if not run.result.deliverable:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""CLI: python -m src.orchestrator [--export PATH] [--dry-run] [--skip-deliver]."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.orchestrator.errors import OrchestratorError
from src.orchestrator.pipeline import run_pulse


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Phase 6 — one weekly pulse run (ingest → … → Docs → mail)"
    )
    parser.add_argument(
        "--export",
        type=Path,
        default=None,
        help="Public Groww review export (default: locate under data/raw/)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run full pipeline but skip live MCP calls (preflight receipt only)",
    )
    parser.add_argument(
        "--skip-deliver",
        action="store_true",
        help="Stop after validate (no Docs/mail); insight artifacts only",
    )
    args = parser.parse_args()

    try:
        result = run_pulse(
            export_path=args.export,
            dry_run=args.dry_run,
            skip_deliver=args.skip_deliver,
        )
    except OrchestratorError as exc:
        print(f"FAIL: {exc}")
        raise SystemExit(1) from exc

    for line in result.log:
        print(line)
    print(
        f"OK: status={result.status} run_id={result.run_id} "
        f"doc_url={result.doc_url} mail={result.mail_status} "
        f"→ {result.status_path}"
    )
    if result.status == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

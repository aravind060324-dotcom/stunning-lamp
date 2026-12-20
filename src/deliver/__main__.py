"""CLI: python -m src.deliver [--validated PATH] [--dry-run]."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.deliver.errors import DeliverError
from src.deliver.pipeline import run_deliver


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Phase 5 deliver validated pulse via Docs + Gmail MCP"
    )
    parser.add_argument(
        "--validated",
        type=Path,
        default=None,
        help="pulse_validated.json (default data/processed/pulse_validated.json)",
    )
    parser.add_argument(
        "--receipt",
        type=Path,
        default=None,
        help="Output delivery_receipt.json",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preflight only — no MCP side effects",
    )
    args = parser.parse_args()

    try:
        run = run_deliver(
            validated_path=args.validated,
            receipt_path=args.receipt,
            dry_run=args.dry_run,
        )
    except DeliverError as exc:
        print(f"FAIL: [{exc.code or 'EC-MCP'}] {exc}")
        raise SystemExit(1) from exc

    for line in run.log:
        print(line)
    print(
        f"OK: status={run.status} doc_url={run.doc_url or '-'} "
        f"mail={run.mail_status or '-'} → {run.receipt_path}"
    )
    if run.status == "failed":
        raise SystemExit(1)
    if run.status == "degraded":
        raise SystemExit(2)


if __name__ == "__main__":
    main()

"""ReviewImporter — load public Groww exports from data/raw (Phase 1 Block A)."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.ingest.errors import IngestError

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW_DIR = REPO_ROOT / "data" / "raw"

SUPPORTED_SUFFIXES = {".json", ".csv"}


@dataclass
class RawExport:
    """Raw rows plus optional package/locale metadata from the export wrapper."""

    path: Path
    rows: list[dict[str, Any]]
    package_id: str | None = None
    locale: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def locate_export(
    raw_dir: Path | None = None,
    path: Path | str | None = None,
) -> Path:
    """
    Resolve a public export file.

    Prefer an explicit path; otherwise pick the newest .json/.csv under data/raw.
    """
    if path is not None:
        export_path = Path(path)
        if not export_path.is_file():
            raise IngestError(
                f"export not found or not readable: {export_path}",
                code="EC-ING-01",
            )
        return export_path

    directory = Path(raw_dir) if raw_dir is not None else DEFAULT_RAW_DIR
    if not directory.is_dir():
        raise IngestError(
            f"raw export directory missing: {directory}",
            code="EC-ING-01",
        )

    candidates = sorted(
        (
            p
            for p in directory.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
        ),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise IngestError(
            f"no public export (.json/.csv) in {directory}",
            code="EC-ING-01",
        )
    return candidates[0]


def load_export(path: Path | str) -> RawExport:
    """Read JSON or CSV public export into raw row dicts."""
    export_path = Path(path)
    if not export_path.is_file():
        raise IngestError(
            f"export not found or not readable: {export_path}",
            code="EC-ING-01",
        )

    suffix = export_path.suffix.lower()
    if suffix == ".json":
        return _load_json(export_path)
    if suffix == ".csv":
        return _load_csv(export_path)
    raise IngestError(
        f"unsupported export format: {suffix} (use .json or .csv)",
        code="EC-ING-04",
    )


def assert_package_matches(
    export: RawExport,
    *,
    expected_package_id: str,
    expected_locale: str | None = None,
) -> None:
    """Abort if export metadata names a different app (EC-ING-11)."""
    if export.package_id and export.package_id != expected_package_id:
        raise IngestError(
            f"wrong app package_id={export.package_id!r}; "
            f"expected {expected_package_id!r}",
            code="EC-ING-11",
        )
    if (
        expected_locale
        and export.locale
        and export.locale != expected_locale
    ):
        raise IngestError(
            f"wrong locale={export.locale!r}; expected {expected_locale!r}",
            code="EC-ING-11",
        )


def _load_json(path: Path) -> RawExport:
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise IngestError(
            f"export not readable: {path}: {exc}",
            code="EC-ING-01",
        ) from exc

    if not text:
        raise IngestError("empty export file", code="EC-ING-01")

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise IngestError(
            f"invalid JSON export: {exc}",
            code="EC-ING-04",
        ) from exc

    package_id: str | None = None
    locale: str | None = None
    metadata: dict[str, Any] = {}
    rows: list[dict[str, Any]]

    if isinstance(payload, list):
        rows = [r for r in payload if isinstance(r, dict)]
    elif isinstance(payload, dict):
        metadata = {
            k: v
            for k, v in payload.items()
            if k not in {"reviews", "data", "items"}
        }
        package_id = _as_optional_str(
            payload.get("package_id")
            or payload.get("packageId")
            or payload.get("app_id")
        )
        locale = _as_optional_str(payload.get("locale") or payload.get("hl"))
        if "reviews" in payload:
            raw_rows = payload.get("reviews")
        elif "data" in payload:
            raw_rows = payload.get("data")
        elif "items" in payload:
            raw_rows = payload.get("items")
        else:
            raise IngestError(
                "JSON object export missing 'reviews' (or data/items) array",
                code="EC-ING-04",
            )
        if not isinstance(raw_rows, list):
            raise IngestError(
                "'reviews' must be an array of objects",
                code="EC-ING-04",
            )
        rows = [r for r in raw_rows if isinstance(r, dict)]
    else:
        raise IngestError(
            "JSON export must be an array or object with reviews",
            code="EC-ING-04",
        )

    if not rows:
        raise IngestError("no reviews in export", code="EC-ING-01")

    return RawExport(
        path=path,
        rows=rows,
        package_id=package_id,
        locale=locale,
        metadata=metadata,
    )


def _load_csv(path: Path) -> RawExport:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise IngestError("CSV export has no header row", code="EC-ING-04")
            rows = [dict(row) for row in reader]
    except OSError as exc:
        raise IngestError(
            f"export not readable: {path}: {exc}",
            code="EC-ING-01",
        ) from exc

    if not rows:
        raise IngestError("no reviews in export", code="EC-ING-01")

    package_id = None
    locale = None
    # Optional metadata columns repeated on rows (taken from first row).
    first = rows[0]
    package_id = _as_optional_str(
        first.get("package_id") or first.get("packageId") or first.get("app_id")
    )
    locale = _as_optional_str(first.get("locale") or first.get("hl"))

    return RawExport(path=path, rows=rows, package_id=package_id, locale=locale)


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None

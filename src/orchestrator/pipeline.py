"""Phase 6 — single weekly entrypoint: Ingest → Themes → Synthesize → Validate → Deliver."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

from src.config import load_pulse_config
from src.config.loader import REPO_ROOT
from src.deliver.errors import DeliverError
from src.deliver.pipeline import DeliverRunResult, run_deliver
from src.ingest.errors import IngestError
from src.ingest.pipeline import run_ingest
from src.orchestrator.errors import OrchestratorError
from src.orchestrator.lock import RunLock
from src.schemas.models import PulseConfig
from src.synthesize.errors import SynthesizeError
from src.synthesize.pipeline import run_synthesize
from src.themes.errors import ThemeError
from src.themes.pipeline import run_themes
from src.validate.pipeline import run_validate

DEFAULT_LOCK_PATH = REPO_ROOT / "data" / "processed" / "run.lock"
DEFAULT_STATUS_PATH = REPO_ROOT / "data" / "processed" / "run_status.json"

StageName = Literal[
    "init",
    "ingest",
    "themes",
    "synthesize",
    "validate",
    "deliver_docs_mail",
    "done",
]


@dataclass
class PulseRunResult:
    run_id: str
    status: Literal["ok", "degraded", "failed"]
    stage: StageName
    status_path: Path
    doc_url: str | None = None
    mail_status: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    deliver: DeliverRunResult | None = None
    stats: dict[str, Any] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)


def run_pulse(
    *,
    config: PulseConfig | None = None,
    export_path: Path | str | None = None,
    lock_path: Path | str | None = None,
    status_path: Path | str | None = None,
    dry_run: bool = False,
    skip_deliver: bool = False,
    as_of: date | None = None,
) -> PulseRunResult:
    """
    One weekly run: P1→P5 with lock, run_status, and Docs-before-Mail.

    Validator is never skippable (EC-ORCH-05). Deliver may be dry-run or
    skipped for local insight-only runs.
    """
    cfg = config or load_pulse_config()
    run_id = uuid.uuid4().hex[:12]
    log: list[str] = []
    lock_file = Path(lock_path) if lock_path else DEFAULT_LOCK_PATH
    status_file = Path(status_path) if status_path else DEFAULT_STATUS_PATH

    stages_done: list[str] = []
    meta: dict[str, Any] = {
        "run_id": run_id,
        "dry_run": dry_run,
        "skip_deliver": skip_deliver,
        "export_path": str(export_path) if export_path else None,
        "export_checksum": None,
        "window_weeks": cfg.ingest.window_weeks,
    }

    _write_status(
        status_file,
        run_id=run_id,
        status="running",
        stage="init",
        stages_done=stages_done,
        meta=meta,
        log=log,
    )

    lock = RunLock(lock_file, run_id=run_id)
    try:
        lock.acquire()
        log.append(f"lock: acquired {lock_file}")
    except OrchestratorError as exc:
        _write_status(
            status_file,
            run_id=run_id,
            status="failed",
            stage="init",
            stages_done=stages_done,
            meta=meta,
            log=log,
            error_code=exc.code,
            error_message=str(exc),
        )
        raise

    result = PulseRunResult(
        run_id=run_id,
        status="failed",
        stage="init",
        status_path=status_file,
        log=log,
    )

    try:
        # --- Phase 1 ---
        result.stage = "ingest"
        _write_status(
            status_file,
            run_id=run_id,
            status="running",
            stage="ingest",
            stages_done=stages_done,
            meta=meta,
            log=log,
        )
        ingest = run_ingest(config=cfg, export_path=export_path, as_of=as_of)
        log.extend(ingest.log)
        meta["export_path"] = str(ingest.source_path)
        meta["export_checksum"] = _file_sha256(ingest.source_path)
        meta["review_count"] = len(ingest.reviews)
        stages_done.append("ingest")
        log.append(f"orch: ingest ok reviews={len(ingest.reviews)}")

        # --- Phase 2 ---
        result.stage = "themes"
        _write_status(
            status_file,
            run_id=run_id,
            status="running",
            stage="themes",
            stages_done=stages_done,
            meta=meta,
            log=log,
        )
        themes = run_themes(config=cfg, reviews=ingest.reviews)
        log.extend(themes.log)
        meta["theme_count"] = themes.stats.get("theme_count")
        meta["top_theme_ids"] = themes.stats.get("top_theme_ids")
        stages_done.append("themes")
        log.append(f"orch: themes ok top={meta['top_theme_ids']}")

        # --- Phase 3 ---
        result.stage = "synthesize"
        _write_status(
            status_file,
            run_id=run_id,
            status="running",
            stage="synthesize",
            stages_done=stages_done,
            meta=meta,
            log=log,
        )
        syn = run_synthesize(
            config=cfg,
            reviews=themes.reviews,
            top_themes=themes.top_themes,
        )
        log.extend(syn.log)
        meta["word_count"] = syn.stats.get("word_count")
        stages_done.append("synthesize")
        log.append(f"orch: synthesize ok words={meta['word_count']}")

        # --- Phase 4 (required — EC-ORCH-05) ---
        result.stage = "validate"
        _write_status(
            status_file,
            run_id=run_id,
            status="running",
            stage="validate",
            stages_done=stages_done,
            meta=meta,
            log=log,
        )
        val = run_validate(
            config=cfg,
            reviews=themes.reviews,
            clustered_themes=list(themes.theme_set.themes),
            top_themes=themes.top_themes,
            draft=syn.pulse,
        )
        log.extend(val.log)
        stages_done.append("validate")
        if not val.result.deliverable:
            codes = ",".join(v.code for v in val.result.violations) or "not-deliverable"
            raise OrchestratorError(
                f"validator blocked delivery [{codes}]",
                code="EC-ORCH-05",
            )
        log.append("orch: validate ok deliverable=true")

        # --- Phase 5 ---
        if skip_deliver:
            log.append("orch: deliver skipped")
            result.status = "ok"
            result.stage = "done"
            result.stats = {
                "review_count": meta["review_count"],
                "theme_count": meta["theme_count"],
                "top_theme_ids": meta["top_theme_ids"],
                "word_count": meta["word_count"],
                "deliverable": True,
                "skipped_deliver": True,
            }
            meta["doc_url"] = None
            meta["mail_status"] = "skipped"
            stages_done.append("deliver_skipped")
        else:
            result.stage = "deliver_docs_mail"
            _write_status(
                status_file,
                run_id=run_id,
                status="running",
                stage="deliver_docs_mail",
                stages_done=stages_done,
                meta=meta,
                log=log,
            )
            deliver = run_deliver(config=cfg, dry_run=dry_run)
            log.extend(deliver.log)
            result.deliver = deliver
            result.doc_url = deliver.doc_url
            result.mail_status = deliver.mail_status
            meta["doc_url"] = deliver.doc_url
            meta["mail_status"] = deliver.mail_status
            stages_done.append("deliver")

            if deliver.status == "failed":
                result.status = "failed"
                result.error_code = deliver.error_code
                result.error_message = deliver.error_message
                raise OrchestratorError(
                    deliver.error_message or "MCP deliver failed",
                    code=deliver.error_code or "EC-MCP-02",
                )
            if deliver.status == "degraded":
                result.status = "degraded"
                result.error_code = deliver.error_code
                result.error_message = deliver.error_message
                log.append(
                    f"orch: degraded doc_url={deliver.doc_url} "
                    f"mail_error={deliver.error_code}"
                )
            else:
                result.status = "ok"
            result.stage = "done"
            result.stats = {
                "review_count": meta["review_count"],
                "theme_count": meta["theme_count"],
                "top_theme_ids": meta["top_theme_ids"],
                "word_count": meta["word_count"],
                "deliverable": True,
                "deliver_status": deliver.status,
                "doc_url": deliver.doc_url,
                "mail_status": deliver.mail_status,
            }

        _write_status(
            status_file,
            run_id=run_id,
            status=result.status,
            stage="done",
            stages_done=stages_done,
            meta=meta,
            log=log,
            error_code=result.error_code,
            error_message=result.error_message,
        )
        log.append(f"orch: finished status={result.status}")
        result.log = log
        return result

    except (IngestError, ThemeError, SynthesizeError, DeliverError) as exc:
        code = getattr(exc, "code", "EC-ORCH-01")
        result.status = "failed"
        result.error_code = code
        result.error_message = str(exc)
        log.append(f"orch: FAIL [{code}] {exc}")
        _write_status(
            status_file,
            run_id=run_id,
            status="failed",
            stage=result.stage,
            stages_done=stages_done,
            meta=meta,
            log=log,
            error_code=code,
            error_message=str(exc),
        )
        result.log = log
        result.stats = {
            "review_count": meta.get("review_count"),
            "theme_count": meta.get("theme_count"),
            "stages_done": list(stages_done),
        }
        raise OrchestratorError(_bare_message(exc), code=code) from exc
    except OrchestratorError as exc:
        result.status = "failed"
        result.error_code = exc.code
        result.error_message = str(exc)
        log.append(f"orch: FAIL [{exc.code}] {exc}")
        _write_status(
            status_file,
            run_id=run_id,
            status="failed",
            stage=result.stage,
            stages_done=stages_done,
            meta=meta,
            log=log,
            error_code=exc.code,
            error_message=str(exc),
        )
        result.log = log
        result.stats = {
            "review_count": meta.get("review_count"),
            "theme_count": meta.get("theme_count"),
            "stages_done": list(stages_done),
        }
        raise
    except Exception as exc:  # noqa: BLE001
        result.status = "failed"
        result.error_code = "EC-ORCH-01"
        result.error_message = str(exc)
        log.append(f"orch: FAIL [EC-ORCH-01] {exc}")
        _write_status(
            status_file,
            run_id=run_id,
            status="failed",
            stage=result.stage,
            stages_done=stages_done,
            meta=meta,
            log=log,
            error_code="EC-ORCH-01",
            error_message=str(exc),
        )
        result.log = log
        raise OrchestratorError(str(exc), code="EC-ORCH-01") from exc
    finally:
        lock.release()
        log.append("lock: released")


def _bare_message(exc: BaseException) -> str:
    text = str(exc)
    if text.startswith("[") and "] " in text:
        return text.split("] ", 1)[1]
    return text


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_status(
    path: Path,
    *,
    run_id: str,
    status: str,
    stage: str,
    stages_done: list[str],
    meta: dict[str, Any],
    log: list[str],
    error_code: str | None = None,
    error_message: str | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": _now_iso(),
        "run_id": run_id,
        "status": status,
        "stage": stage,
        "stages_done": list(stages_done),
        "meta": meta,
        "error_code": error_code,
        "error_message": error_message,
        "log": list(log),
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )

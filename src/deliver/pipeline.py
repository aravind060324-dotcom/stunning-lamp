"""Phase 5 end-to-end: validated pulse → Docs MCP → Mail MCP → receipt."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from src.config import load_pulse_config
from src.config.loader import REPO_ROOT
from src.deliver.docs_client import DocsMcpClient
from src.deliver.errors import DeliverError
from src.deliver.gmail_client import GmailMcpClient
from src.deliver.mcp_transport import McpTransport, StreamableHttpMcp, StubMcp
from src.schemas.models import PulseConfig, WeeklyPulse
from src.validate.pipeline import DEFAULT_VALIDATED_PATH, load_validated

DEFAULT_RECEIPT_PATH = REPO_ROOT / "data" / "processed" / "delivery_receipt.json"
DEFAULT_MCP_URL = "http://reimagined-spoon.railway.internal/mcp"


@dataclass
class DeliverRunResult:
    status: Literal["ok", "degraded", "failed"]
    doc_url: str | None
    mail_status: str | None
    receipt_path: Path
    pulse: WeeklyPulse | None = None
    error_code: str | None = None
    error_message: str | None = None
    stats: dict[str, Any] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)


def resolve_mcp_url(config: PulseConfig) -> str:
    """Env override wins (public Railway URL for local machines)."""
    env_url = (os.environ.get("PULSE_MCP_URL") or "").strip()
    if env_url:
        return env_url
    return (config.deliver.mcp.url or DEFAULT_MCP_URL).strip()


def resolve_mcp_mode(config: PulseConfig) -> Literal["http", "stub"]:
    env_mode = (os.environ.get("PULSE_MCP_MODE") or "").strip().lower()
    if env_mode in {"http", "stub"}:
        return env_mode  # type: ignore[return-value]
    return config.deliver.mcp.mode


def build_transport(config: PulseConfig, *, transport: McpTransport | None = None) -> McpTransport:
    if transport is not None:
        return transport
    mode = resolve_mcp_mode(config)
    if mode == "stub":
        return StubMcp()
    token = (os.environ.get("MCP_AUTH_TOKEN") or "").strip()
    return StreamableHttpMcp(
        url=resolve_mcp_url(config),
        auth_token=token,
        timeout_seconds=float(config.deliver.mcp.timeout_seconds),
    )


def run_deliver(
    *,
    config: PulseConfig | None = None,
    validated_path: Path | str | None = None,
    receipt_path: Path | str | None = None,
    transport: McpTransport | None = None,
    dry_run: bool = False,
) -> DeliverRunResult:
    """
    Deliver a Phase 4 validated pulse via MCP (Docs first, then mail).

    Ordering invariant EC-MCP-04: never send email if Docs failed.
    """
    cfg = config or load_pulse_config()
    log: list[str] = []
    validated_file = Path(validated_path) if validated_path else DEFAULT_VALIDATED_PATH
    out_file = Path(receipt_path) if receipt_path else DEFAULT_RECEIPT_PATH

    deliverable, pulse, violations = load_validated(validated_file)
    log.append(f"load: validated from {validated_file} deliverable={deliverable}")

    if not deliverable or pulse is None:
        codes = ",".join(v.code for v in violations) or "not-deliverable"
        raise DeliverError(
            f"nothing to deliver (deliverable=false) [{codes}]",
            code="EC-ORCH-05",
        )

    doc_id = (cfg.deliver.doc_id or "").strip()
    email_to = (cfg.deliver.email_to or "").strip()
    title = (cfg.deliver.title or "Groww Weekly Review Pulse").strip()

    if not doc_id or not email_to:
        raise DeliverError(
            "deliver.doc_id and deliver.email_to are required (EC-CFG-04)",
            code="EC-CFG-04",
        )

    log.append(f"preflight: doc_id={doc_id} email_to={email_to} title={title}")

    if dry_run:
        log.append("dry_run: skipping MCP calls")
        receipt = {
            "generated_at": _now_iso(),
            "status": "dry_run",
            "doc_id": doc_id,
            "email_to": email_to,
            "title": title,
            "week_of": pulse.week_of.isoformat(),
            "mcp_url": resolve_mcp_url(cfg),
            "mcp_mode": resolve_mcp_mode(cfg),
            "log": log,
        }
        _write_json(out_file, receipt)
        return DeliverRunResult(
            status="ok",
            doc_url=None,
            mail_status="skipped_dry_run",
            receipt_path=out_file,
            pulse=pulse,
            stats={"dry_run": True},
            log=log,
        )

    mcp = build_transport(cfg, transport=transport)
    owned = transport is None
    try:
        tools = mcp.list_tools()
        log.append(f"mcp: tools={tools}")
        required = {"append_to_google_doc", "send_email"}
        missing = required - set(tools)
        if missing:
            raise DeliverError(
                f"MCP tool schema mismatch; missing {sorted(missing)} (EC-MCP-07)",
                code="EC-MCP-07",
            )

        docs = DocsMcpClient(mcp, retries=cfg.deliver.mcp.retries)
        mail = GmailMcpClient(mcp, retries=max(0, cfg.deliver.mcp.retries - 1))

        content = _docs_payload(pulse, title=title)
        try:
            docs_result = docs.append(document_id=doc_id, content=content)
        except DeliverError as exc:
            log.append(f"docs: FAIL {exc.code} {exc}")
            _write_receipt(
                out_file,
                status="failed",
                pulse=pulse,
                doc_id=doc_id,
                email_to=email_to,
                title=title,
                doc_url=None,
                mail_status=None,
                error_code=exc.code or "EC-MCP-02",
                error_message=str(exc),
                log=log,
                mcp_url=resolve_mcp_url(cfg),
            )
            return DeliverRunResult(
                status="failed",
                doc_url=None,
                mail_status=None,
                receipt_path=out_file,
                pulse=pulse,
                error_code=exc.code or "EC-MCP-02",
                error_message=str(exc),
                stats={"docs_ok": False},
                log=log,
            )

        log.append(f"docs: OK url={docs_result.doc_url}")
        pulse_with_url = pulse.model_copy(update={"doc_url": docs_result.doc_url})

        try:
            mail_result = mail.send_pulse_notice(
                email_to=email_to,
                pulse=pulse_with_url,
                doc_url=docs_result.doc_url,
                title=title,
            )
        except DeliverError as exc:
            # EC-MCP-03 degraded: Doc succeeded, mail failed
            log.append(f"mail: FAIL {exc.code} {exc} (doc_url retained)")
            _write_receipt(
                out_file,
                status="degraded",
                pulse=pulse_with_url,
                doc_id=doc_id,
                email_to=email_to,
                title=title,
                doc_url=docs_result.doc_url,
                mail_status="error",
                error_code=exc.code or "EC-MCP-03",
                error_message=str(exc),
                log=log,
                mcp_url=resolve_mcp_url(cfg),
            )
            return DeliverRunResult(
                status="degraded",
                doc_url=docs_result.doc_url,
                mail_status="error",
                receipt_path=out_file,
                pulse=pulse_with_url,
                error_code=exc.code or "EC-MCP-03",
                error_message=str(exc),
                stats={"docs_ok": True, "mail_ok": False},
                log=log,
            )

        log.append(f"mail: OK status={mail_result.status} message_id={mail_result.message_id}")
        _write_receipt(
            out_file,
            status="ok",
            pulse=pulse_with_url,
            doc_id=doc_id,
            email_to=email_to,
            title=title,
            doc_url=docs_result.doc_url,
            mail_status=mail_result.status,
            error_code=None,
            error_message=None,
            log=log,
            mcp_url=resolve_mcp_url(cfg),
            mail_message_id=mail_result.message_id,
        )
        return DeliverRunResult(
            status="ok",
            doc_url=docs_result.doc_url,
            mail_status=mail_result.status,
            receipt_path=out_file,
            pulse=pulse_with_url,
            stats={"docs_ok": True, "mail_ok": True},
            log=log,
        )
    finally:
        if owned:
            mcp.close()


def _docs_payload(pulse: WeeklyPulse, *, title: str) -> str:
    header = f"# {title} — week of {pulse.week_of.isoformat()}\n\n"
    body = pulse.body_markdown.strip()
    if body.startswith("#"):
        return body + "\n"
    return header + body + "\n"


def _write_receipt(
    path: Path,
    *,
    status: str,
    pulse: WeeklyPulse,
    doc_id: str,
    email_to: str,
    title: str,
    doc_url: str | None,
    mail_status: str | None,
    error_code: str | None,
    error_message: str | None,
    log: list[str],
    mcp_url: str,
    mail_message_id: str | None = None,
) -> None:
    payload = {
        "generated_at": _now_iso(),
        "status": status,
        "doc_id": doc_id,
        "email_to": email_to,
        "title": title,
        "week_of": pulse.week_of.isoformat(),
        "doc_url": doc_url,
        "mail_status": mail_status,
        "mail_message_id": mail_message_id,
        "error_code": error_code,
        "error_message": error_message,
        "mcp_url": mcp_url,
        "pulse": pulse.model_dump(mode="json"),
        "log": list(log),
    }
    _write_json(path, payload)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


__all__ = [
    "DeliverRunResult",
    "DEFAULT_RECEIPT_PATH",
    "DEFAULT_MCP_URL",
    "run_deliver",
    "resolve_mcp_url",
    "resolve_mcp_mode",
    "build_transport",
]

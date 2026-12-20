"""GmailMcpClient — send_email via MCP after Docs success (Phase 5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.deliver.errors import DeliverError
from src.deliver.mcp_transport import McpTransport, call_with_retries
from src.schemas.models import WeeklyPulse


@dataclass
class MailSendResult:
    status: str
    message_id: str | None = None
    raw: dict[str, Any] | None = None


class GmailMcpClient:
    """Email the operator/alias with Doc link + short summary (EC-MCP-08)."""

    TOOL = "send_email"

    def __init__(self, transport: McpTransport, *, retries: int = 1) -> None:
        self._transport = transport
        self._retries = retries

    def send_pulse_notice(
        self,
        *,
        email_to: str,
        pulse: WeeklyPulse,
        doc_url: str,
        title: str,
    ) -> MailSendResult:
        if not email_to.strip():
            raise DeliverError("deliver.email_to is empty", code="EC-CFG-04")
        if not doc_url.strip():
            raise DeliverError("doc_url required before mail (Docs-first)", code="EC-MCP-04")

        subject = f"{title} — week of {pulse.week_of.isoformat()}"
        body = build_email_body(pulse=pulse, doc_url=doc_url, title=title)
        raw = call_with_retries(
            self._transport,
            self.TOOL,
            {
                "to": email_to.strip(),
                "subject": subject,
                "body": body,
            },
            retries=self._retries,
        )
        return MailSendResult(
            status=str(raw.get("status") or "ok"),
            message_id=str(raw.get("messageId") or raw.get("message_id") or "") or None,
            raw=raw,
        )


def build_email_body(*, pulse: WeeklyPulse, doc_url: str, title: str) -> str:
    """Prefer Doc link + short summary over full dump (EC-MCP-08)."""
    themes = ", ".join(t.label for t in pulse.top_themes)
    lines = [
        f"{title}",
        f"Week of: {pulse.week_of.isoformat()}",
        f"Product: {pulse.product}",
        "",
        f"Full pulse: {doc_url}",
        "",
        f"Top themes: {themes}",
        "",
        "Open the Doc for verbatim quotes and action ideas.",
    ]
    return "\n".join(lines)


__all__ = ["GmailMcpClient", "MailSendResult", "build_email_body"]

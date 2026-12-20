"""DocsMcpClient — append_to_google_doc via MCP (Phase 5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.deliver.errors import DeliverError
from src.deliver.mcp_transport import McpTransport, call_with_retries


@dataclass
class DocsAppendResult:
    doc_url: str
    title: str | None = None
    document_id: str | None = None
    raw: dict[str, Any] | None = None


class DocsMcpClient:
    """Publish pulse body to Google Docs through MCP only."""

    TOOL = "append_to_google_doc"

    def __init__(
        self,
        transport: McpTransport,
        *,
        retries: int = 2,
        add_timestamp: bool = True,
    ) -> None:
        self._transport = transport
        self._retries = retries
        self._add_timestamp = add_timestamp

    def append(self, *, document_id: str, content: str) -> DocsAppendResult:
        if not document_id.strip():
            raise DeliverError("deliver.doc_id is empty", code="EC-CFG-04")
        if not content.strip():
            raise DeliverError("Docs content is empty", code="EC-MCP-02")

        payload = {
            "document_id": document_id.strip(),
            "content": content,
            "add_timestamp": self._add_timestamp,
        }
        raw = call_with_retries(
            self._transport,
            self.TOOL,
            payload,
            retries=self._retries,
        )
        doc_url = _extract_doc_url(raw, document_id)
        return DocsAppendResult(
            doc_url=doc_url,
            title=str(raw.get("title")) if raw.get("title") else None,
            document_id=str(raw.get("documentId") or raw.get("document_id") or document_id),
            raw=raw,
        )


def _extract_doc_url(raw: dict[str, Any], document_id: str) -> str:
    for key in ("url", "doc_url", "documentUrl"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    # Fallback if MCP only returns documentId
    return f"https://docs.google.com/document/d/{document_id}/edit"


__all__ = ["DocsMcpClient", "DocsAppendResult"]

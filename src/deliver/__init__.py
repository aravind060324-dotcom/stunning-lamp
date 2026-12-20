"""Google Docs and Gmail MCP delivery (Phase 5)."""

from src.deliver.docs_client import DocsAppendResult, DocsMcpClient
from src.deliver.errors import DeliverError
from src.deliver.gmail_client import GmailMcpClient, MailSendResult, build_email_body
from src.deliver.mcp_transport import StubMcp, StreamableHttpMcp
from src.deliver.pipeline import DeliverRunResult, run_deliver

__all__ = [
    "DeliverError",
    "DeliverRunResult",
    "DocsAppendResult",
    "DocsMcpClient",
    "GmailMcpClient",
    "MailSendResult",
    "StubMcp",
    "StreamableHttpMcp",
    "build_email_body",
    "run_deliver",
]

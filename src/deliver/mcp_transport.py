"""Minimal Streamable HTTP MCP client for reimagined-spoon (/mcp + Bearer)."""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from src.deliver.errors import DeliverError

PROTOCOL_VERSION = "2024-11-05"
CLIENT_NAME = "groww-review-pulse"
CLIENT_VERSION = "0.0.1"


class McpTransport(Protocol):
    """Callable surface used by Docs/Gmail clients."""

    def list_tools(self) -> list[str]:
        ...

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        ...

    def close(self) -> None:
        ...


@dataclass
class StreamableHttpMcp:
    """
    MCP Streamable HTTP session against reimagined-spoon.

    POST /mcp with Authorization: Bearer <token> and Mcp-Session-Id after initialize.
    """

    url: str
    auth_token: str
    timeout_seconds: float = 30.0
    _client: httpx.Client | None = field(default=None, init=False, repr=False)
    _session_id: str | None = field(default=None, init=False, repr=False)
    _req_id: int = field(default=0, init=False, repr=False)
    _initialized: bool = field(default=False, init=False, repr=False)

    def _ensure_client(self) -> httpx.Client:
        if self._client is None:
            if not self.auth_token.strip():
                raise DeliverError(
                    "MCP_AUTH_TOKEN missing — cannot authenticate Streamable HTTP MCP",
                    code="EC-MCP-01",
                )
            self._client = httpx.Client(
                timeout=httpx.Timeout(self.timeout_seconds, read=max(self.timeout_seconds, 120.0)),
                headers={
                    "Authorization": f"Bearer {self.auth_token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                },
            )
        return self._client

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        client = self._ensure_client()
        try:
            resp = client.post(self.url, json=payload, headers=self._headers())
        except httpx.TimeoutException as exc:
            raise DeliverError(f"MCP timeout talking to {self.url}: {exc}", code="EC-MCP-09") from exc
        except httpx.HTTPError as exc:
            raise DeliverError(f"MCP transport error: {exc}", code="EC-MCP-01") from exc

        if resp.status_code == 401:
            raise DeliverError(
                "MCP auth failed (HTTP 401) — check MCP_AUTH_TOKEN / re-auth",
                code="EC-MCP-01",
            )

        session_hdr = resp.headers.get("mcp-session-id")
        if session_hdr:
            self._session_id = session_hdr

        if resp.status_code in (202, 204) or not resp.text.strip():
            return {}

        if resp.status_code >= 400:
            raise DeliverError(
                f"MCP HTTP {resp.status_code}: {resp.text[:300]}",
                code="EC-MCP-01",
            )

        content_type = resp.headers.get("content-type", "")
        if "text/event-stream" in content_type:
            return _parse_sse_json(resp.text)

        try:
            return resp.json()
        except json.JSONDecodeError as exc:
            raise DeliverError(f"MCP returned non-JSON body: {resp.text[:200]}", code="EC-MCP-07") from exc

    def initialize(self) -> None:
        if self._initialized:
            return
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": CLIENT_NAME, "version": CLIENT_VERSION},
            },
        }
        body = self._post(payload)
        if "error" in body:
            raise DeliverError(
                f"MCP initialize failed: {body['error']}",
                code="EC-MCP-01",
            )
        # notifications/initialized (no id)
        self._post(
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
            }
        )
        self._initialized = True

    def list_tools(self) -> list[str]:
        self.initialize()
        body = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/list",
                "params": {},
            }
        )
        if "error" in body:
            raise DeliverError(f"tools/list failed: {body['error']}", code="EC-MCP-07")
        tools = (body.get("result") or {}).get("tools") or []
        return [str(t.get("name")) for t in tools if t.get("name")]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.initialize()
        body = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
        )
        if "error" in body:
            raise DeliverError(
                f"tools/call {name} failed: {body['error']}",
                code="EC-MCP-02" if name == "append_to_google_doc" else "EC-MCP-03",
            )
        result = body.get("result") or {}
        if result.get("isError"):
            text = _content_text(result)
            raise DeliverError(
                f"MCP tool {name} isError: {text}",
                code="EC-MCP-02" if name == "append_to_google_doc" else "EC-MCP-03",
            )
        return _structured_or_json_text(result)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
        self._session_id = None
        self._initialized = False


@dataclass
class StubMcp:
    """In-memory MCP for unit tests (no network)."""

    fail_docs: bool = False
    fail_mail: bool = False
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def list_tools(self) -> list[str]:
        return ["append_to_google_doc", "send_email"]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, dict(arguments)))
        if name == "append_to_google_doc":
            if self.fail_docs:
                raise DeliverError("stub docs failure", code="EC-MCP-02")
            doc_id = arguments.get("document_id") or "stub-doc"
            return {
                "title": "Stub Pulse Doc",
                "url": f"https://docs.google.com/document/d/{doc_id}/edit",
                "documentId": doc_id,
            }
        if name == "send_email":
            if self.fail_mail:
                raise DeliverError("stub mail failure", code="EC-MCP-03")
            return {
                "messageId": f"stub-{uuid.uuid4().hex[:8]}",
                "status": "sent",
                "provider": "stub",
            }
        raise DeliverError(f"unknown stub tool: {name}", code="EC-MCP-07")

    def close(self) -> None:
        return None


def call_with_retries(
    transport: McpTransport,
    name: str,
    arguments: dict[str, Any],
    *,
    retries: int = 2,
    backoff_seconds: float = 0.5,
) -> dict[str, Any]:
    """Retry transient MCP tool failures (EC-MCP-02/09)."""
    attempt = 0
    last_err: DeliverError | None = None
    while attempt <= retries:
        try:
            return transport.call_tool(name, arguments)
        except DeliverError as exc:
            last_err = exc
            if exc.code not in {"EC-MCP-02", "EC-MCP-09", "EC-MCP-01"}:
                raise
            if attempt >= retries:
                raise
            time.sleep(backoff_seconds * (2**attempt))
            attempt += 1
    assert last_err is not None
    raise last_err


def _content_text(result: dict[str, Any]) -> str:
    parts: list[str] = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text") or ""))
    return "\n".join(parts).strip() or json.dumps(result)


def _structured_or_json_text(result: dict[str, Any]) -> dict[str, Any]:
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    text = _content_text(result)
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {"text": text}
    except json.JSONDecodeError:
        return {"text": text}


def _parse_sse_json(raw: str) -> dict[str, Any]:
    """Extract the last JSON-RPC payload from an SSE body."""
    data_blocks: list[str] = []
    current: list[str] = []
    for line in raw.splitlines():
        if line.startswith("data:"):
            current.append(line[5:].lstrip())
        elif line.strip() == "" and current:
            data_blocks.append("\n".join(current))
            current = []
    if current:
        data_blocks.append("\n".join(current))
    for block in reversed(data_blocks):
        block = block.strip()
        if not block:
            continue
        try:
            return json.loads(block)
        except json.JSONDecodeError:
            continue
    # Fallback: first {...} blob
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    raise DeliverError(f"could not parse SSE MCP response: {raw[:200]}", code="EC-MCP-07")


__all__ = [
    "McpTransport",
    "StreamableHttpMcp",
    "StubMcp",
    "call_with_retries",
]

# Phase 5 — MCP delivery (reimagined-spoon)

Wire-up notes for Google Docs + email via the owner MCP server.

## Server

| | |
| --- | --- |
| Repo | https://github.com/aravind060324-dotcom/reimagined-spoon |
| Tools | `append_to_google_doc`, `send_email` |
| Transport | Streamable HTTP `POST /mcp` + Bearer token |
| Private (Railway) | `http://reimagined-spoon.railway.internal/mcp` |
| Public | `https://<your-app>.up.railway.app/mcp` (generate domain in Railway) |

`*.railway.internal` is only reachable from services on the same Railway private network. Local machines and Cursor on your laptop must use the **public** URL (or stdio spawn of the MCP repo).

## Env

| Variable | Required | Purpose |
| --- | --- | --- |
| `MCP_AUTH_TOKEN` | yes (http mode) | Bearer for `/mcp` |
| `PULSE_MCP_URL` | optional | Overrides `deliver.mcp.url` (use public URL locally) |
| `PULSE_MCP_MODE` | optional | `http` or `stub` |

Never commit tokens. Keep `doc_id` / `email_to` in `config/pulse.yaml` (or a private override).

## Config (`config/pulse.yaml`)

```yaml
deliver:
  doc_id: "<Google Doc id from /d/<id>/…>"
  title: "Groww Weekly Review Pulse"
  email_to: "you@example.com"
  mcp:
    mode: http
    url: "http://reimagined-spoon.railway.internal/mcp"
    retries: 2
    timeout_seconds: 30
```

## Run

```bash
# After Phase 4 leaves data/processed/pulse_validated.json with deliverable=true
set MCP_AUTH_TOKEN=…
set PULSE_MCP_URL=https://<app>.up.railway.app/mcp   # local machines
python -m src.deliver --dry-run   # preflight only
python -m src.deliver             # Docs then mail → delivery_receipt.json
```

## Ordering

Docs succeed → capture `doc_url` → then `send_email`. Docs fail → **no email** (`EC-MCP-02`). Mail fail after Docs → degraded receipt with Doc URL (`EC-MCP-03`).

## Cursor IDE (optional)

For agent chat tools (not the Python pipeline), point Cursor at the same server:

**HTTP (public Railway):**

```json
{
  "mcpServers": {
    "workspace-actions": {
      "url": "https://<app>.up.railway.app/mcp",
      "headers": {
        "Authorization": "Bearer ${env:MCP_AUTH_TOKEN}"
      }
    }
  }
}
```

**stdio (local clone of reimagined-spoon):** see that repo’s `examples/cursor-mcp.json`.

This Review Agent session may already expose the same tools as `user-google-workspace`; the Phase 5 Python clients talk to **reimagined-spoon** over HTTP as configured above.
